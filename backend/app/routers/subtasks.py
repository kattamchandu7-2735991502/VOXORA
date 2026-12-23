from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_client_ip, get_current_user
from ..database import get_db
from ..events import emit_realtime_event
from ..models import (
    Department,
    Grievance,
    GrievanceSubtask,
    Remark,
    StatusHistory,
    User,
)
from ..schemas import (
    SubtaskAddRequest,
    SubtaskAssignRequest,
    SubtaskCompleteRequest,
    SubtaskDeadlineRequest,
    SubtaskRemoveRequest,
    SubtaskWaiveRequest,
)
from ..services import (
    can_manage_subtask_dept,
    can_view_grievance,
    generate_task_code,
    get_sla_hours,
    log_audit,
    notify_user,
    pick_least_loaded_officer,
    record_external_handoffs,
    serialize_subtask,
)

router = APIRouter(prefix="/api", tags=["subtasks"])


def _recompute_parent_multi_dept_unlocks(db: Session, g: Grievance, actor: User, completed_subtask: GrievanceSubtask, condition_answer: str | None) -> None:
    subtasks = (
        db.query(GrievanceSubtask)
        .filter(GrievanceSubtask.grievance_id == g.id)
        .order_by(GrievanceSubtask.step_order)
        .all()
    )

    # Check if there is a conditional step directly depending on completed_subtask
    conditional_children = [
        s for s in subtasks if s.depends_on_subtask_id == completed_subtask.id and s.is_conditional
    ]
    for cond in conditional_children:
        if condition_answer == "NO":
            cond.condition_answer = "NO"
            cond.status = "NOT_REQUIRED"
            cond.completed_at = datetime.now(timezone.utc)
            cond.completion_notes = f"Marked NOT_REQUIRED after Step {completed_subtask.step_order} answered No."
            db.add(
                StatusHistory(
                    grievance_id=g.id,
                    subtask_id=cond.id,
                    old_status="BLOCKED_BY_DEPENDENCY",
                    new_status="NOT_REQUIRED",
                    changed_by_id=actor.id,
                    note=f"Auto-skipped: '{cond.condition_question}' answered No.",
                )
            )
            # Unlock any downstream step that depended on cond
            for downstream in subtasks:
                if downstream.depends_on_subtask_id == cond.id and downstream.status == "BLOCKED_BY_DEPENDENCY":
                    downstream.status = "PENDING"
                    db.add(
                        StatusHistory(
                            grievance_id=g.id,
                            subtask_id=downstream.id,
                            old_status="BLOCKED_BY_DEPENDENCY",
                            new_status="PENDING",
                            changed_by_id=actor.id,
                            note=f"Unlocked after Step {completed_subtask.step_order} completed (Step {cond.step_order} not required).",
                        )
                    )
                    notify_user(
                        db,
                        downstream.assigned_officer_id,
                        f"Task Unlocked: {g.tracking_id}",
                        f"Step {downstream.step_order} '{downstream.title}' is now PENDING and ready for action.",
                        grievance_id=g.id,
                    )
        else:
            cond.condition_answer = "YES"
            cond.status = "PENDING"
            db.add(
                StatusHistory(
                    grievance_id=g.id,
                    subtask_id=cond.id,
                    old_status="BLOCKED_BY_DEPENDENCY",
                    new_status="PENDING",
                    changed_by_id=actor.id,
                    note=f"Unlocked after Step {completed_subtask.step_order} answered Yes to '{cond.condition_question}'.",
                )
            )
            notify_user(
                db,
                cond.assigned_officer_id,
                f"Action Required: {g.tracking_id}",
                f"Step {cond.step_order} '{cond.title}' is unlocked and assigned to you.",
                grievance_id=g.id,
            )

    # Check non-conditional direct dependents
    for child in subtasks:
        if child.depends_on_subtask_id == completed_subtask.id and not child.is_conditional and child.status == "BLOCKED_BY_DEPENDENCY":
            child.status = "PENDING"
            db.add(
                StatusHistory(
                    grievance_id=g.id,
                    subtask_id=child.id,
                    old_status="BLOCKED_BY_DEPENDENCY",
                    new_status="PENDING",
                    changed_by_id=actor.id,
                    note=f"Unlocked after prerequisite Step {completed_subtask.step_order} finished.",
                )
            )
            notify_user(
                db,
                child.assigned_officer_id,
                f"Task Unlocked: {g.tracking_id}",
                f"Step {child.step_order} '{child.title}' is now ready for action.",
                grievance_id=g.id,
            )


@router.post("/grievances/{grievance_id}/subtasks", status_code=status.HTTP_201_CREATED)
def add_supporting_department(
    grievance_id: int,
    payload: SubtaskAddRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can add supporting departments.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="You do not have access to this grievance.")

    dept = db.query(Department).filter(Department.id == payload.department_id, Department.is_active.is_(True)).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Target department not found.")

    existing_subs = db.query(GrievanceSubtask).filter(GrievanceSubtask.grievance_id == g.id).order_by(GrievanceSubtask.step_order).all()

    # If turning a single-dept case into multi-dept mid-lifecycle, create a primary Lead Nodal step first
    if not existing_subs:
        lead_sla = get_sla_hours(db, g.primary_department_id, g.priority)
        lead_code = g.primary_department.code if g.primary_department else "GEN"
        lead = GrievanceSubtask(
            grievance_id=g.id,
            task_code=generate_task_code(db, lead_code),
            department_id=g.primary_department_id,
            assigned_officer_id=g.assigned_officer_id,
            step_order=1,
            title=f"Lead Nodal Action — {g.primary_department.name if g.primary_department else g.category}",
            description=g.summary or g.title,
            is_primary=True,
            is_conditional=False,
            status="IN_PROGRESS" if g.status != "RESOLVED" else "COMPLETED",
            sla_due_at=g.sla_due_at or (datetime.now(timezone.utc) + timedelta(hours=lead_sla)),
        )
        db.add(lead)
        db.flush()
        existing_subs = [lead]

    next_order = max(s.step_order for s in existing_subs) + 1
    dep_id = payload.depends_on_subtask_id
    initial_status = "PENDING"
    if dep_id is not None:
        dep_sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == dep_id, GrievanceSubtask.grievance_id == g.id).first()
        if not dep_sub:
            raise HTTPException(status_code=400, detail="Prerequisite sub-task not found on this grievance.")
        if dep_sub.status not in {"COMPLETED", "WAIVED", "NOT_REQUIRED"}:
            initial_status = "BLOCKED_BY_DEPENDENCY"

    officer = pick_least_loaded_officer(db, dept.id, g.state, g.district, g.ward)
    sla_h = get_sla_hours(db, dept.id, g.priority)
    sub = GrievanceSubtask(
        grievance_id=g.id,
        task_code=generate_task_code(db, dept.code),
        department_id=dept.id,
        assigned_officer_id=officer.id if officer else None,
        step_order=next_order,
        title=payload.title.strip(),
        description=payload.description.strip(),
        is_primary=False,
        is_conditional=payload.is_conditional,
        depends_on_subtask_id=dep_id,
        condition_question=payload.condition_question.strip(),
        status=initial_status,
        sla_due_at=datetime.now(timezone.utc) + timedelta(hours=sla_h),
    )
    g.is_multi_dept = True
    db.add(sub)
    db.flush()

    db.add(
        Remark(
            grievance_id=g.id,
            author_id=current_user.id,
            department_id=current_user.department_id,
            visibility="inter_dept",
            content=f"Added supporting department {dept.name} (Step {next_order}): {sub.title}.",
        )
    )
    db.add(
        StatusHistory(
            grievance_id=g.id,
            subtask_id=sub.id,
            old_status="",
            new_status=initial_status,
            changed_by_id=current_user.id,
            note=f"Linked supporting department: {dept.name} (Step {next_order}).",
        )
    )
    if officer:
        notify_user(
            db,
            officer.id,
            f"Joined Multi-Dept Case: {g.tracking_id}",
            f"Assigned Step {next_order} ({sub.title}) — current status: {initial_status}.",
            grievance_id=g.id,
        )
    notify_user(
        db,
        g.citizen_id,
        f"Coordinated Update: {g.tracking_id}",
        f"{dept.name} has been linked to your complaint under the same tracking ID.",
        grievance_id=g.id,
    )
    record_external_handoffs(db, g)
    log_audit(db, current_user, "SUBTASK_ADDED", "grievance", g.id, {"dept": dept.name, "step": next_order}, get_client_ip(request))
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/start")
def start_subtask(
    subtask_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if not can_manage_subtask_dept(current_user, sub):
        raise HTTPException(status_code=403, detail="Only the assigned officer or department admin can start this sub-task.")
    if sub.status == "BLOCKED_BY_DEPENDENCY":
        raise HTTPException(status_code=400, detail="This sub-task is blocked by an incomplete prerequisite step.")
    if sub.status not in {"PENDING", "ESCALATED"}:
        raise HTTPException(status_code=400, detail=f"Cannot start sub-task from status '{sub.status}'.")

    old = sub.status
    sub.status = "IN_PROGRESS"
    db.add(
        StatusHistory(
            grievance_id=sub.grievance_id,
            subtask_id=sub.id,
            old_status=old,
            new_status="IN_PROGRESS",
            changed_by_id=current_user.id,
            note=f"Started Step {sub.step_order} ({sub.department.name if sub.department else ''}).",
        )
    )
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/complete")
def complete_subtask(
    subtask_id: int,
    payload: SubtaskCompleteRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if not can_manage_subtask_dept(current_user, sub):
        raise HTTPException(status_code=403, detail="You are not authorized to complete this sub-task.")
    if sub.status == "BLOCKED_BY_DEPENDENCY":
        raise HTTPException(status_code=400, detail="Cannot complete a sub-task that is BLOCKED_BY_DEPENDENCY.")
    if sub.status in {"COMPLETED", "WAIVED", "NOT_REQUIRED"}:
        raise HTTPException(status_code=400, detail=f"Sub-task is already {sub.status}.")

    g = sub.grievance
    # Check if completing this step requires answering a conditional child question
    cond_child = (
        db.query(GrievanceSubtask)
        .filter(
            GrievanceSubtask.grievance_id == g.id,
            GrievanceSubtask.depends_on_subtask_id == sub.id,
            GrievanceSubtask.is_conditional.is_(True),
        )
        .first()
    )
    if cond_child and payload.condition_answer not in {"YES", "NO"}:
        raise HTTPException(
            status_code=400,
            detail=f"Please answer '{cond_child.condition_question}' (YES or NO) before completing this step.",
        )

    old = sub.status
    sub.status = "COMPLETED"
    sub.completed_at = datetime.now(timezone.utc)
    sub.completion_notes = payload.completion_notes.strip()
    db.add(
        StatusHistory(
            grievance_id=g.id,
            subtask_id=sub.id,
            old_status=old,
            new_status="COMPLETED",
            changed_by_id=current_user.id,
            note=f"Completed Step {sub.step_order}: {sub.title}." + (f" ({sub.completion_notes})" if sub.completion_notes else ""),
        )
    )

    _recompute_parent_multi_dept_unlocks(db, g, current_user, sub, payload.condition_answer)

    notify_user(
        db,
        g.citizen_id,
        f"Progress Update: {g.tracking_id}",
        f"Step {sub.step_order} ({sub.department.name if sub.department else ''}) has been completed.",
        grievance_id=g.id,
    )
    log_audit(
        db,
        current_user,
        "SUBTASK_COMPLETED",
        "subtask",
        sub.id,
        {"grievance_id": g.id, "step": sub.step_order, "condition_answer": payload.condition_answer},
        get_client_ip(request),
    )
    db.commit()
    db.refresh(sub)
    return {
        "subtask": serialize_subtask(sub),
        "all_subtasks": [
            serialize_subtask(s)
            for s in db.query(GrievanceSubtask).filter(GrievanceSubtask.grievance_id == g.id).order_by(GrievanceSubtask.step_order).all()
        ],
    }


@router.post("/subtasks/{subtask_id}/waive")
def waive_subtask(
    subtask_id: int,
    payload: SubtaskWaiveRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only a Department Admin or Super Admin can waive a sub-task.")
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if current_user.role == "dept_admin" and current_user.department_id != sub.department_id:
        raise HTTPException(status_code=403, detail="You can only waive sub-tasks belonging to your department.")

    old = sub.status
    sub.status = "WAIVED"
    sub.waived_by_id = current_user.id
    sub.waive_reason = payload.reason.strip()
    sub.completed_at = datetime.now(timezone.utc)

    db.add(
        StatusHistory(
            grievance_id=sub.grievance_id,
            subtask_id=sub.id,
            old_status=old,
            new_status="WAIVED",
            changed_by_id=current_user.id,
            note=f"Sub-task waived by {current_user.full_name}: {sub.waive_reason}",
        )
    )
    # Unlock any downstream dependent steps
    _recompute_parent_multi_dept_unlocks(db, sub.grievance, current_user, sub, "NO")
    log_audit(db, current_user, "SUBTASK_WAIVED", "subtask", sub.id, {"reason": sub.waive_reason}, get_client_ip(request))
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/assign")
def assign_subtask_officer(
    subtask_id: int,
    payload: SubtaskAssignRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only a Department Admin or Super Admin can reassign sub-tasks.")
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if current_user.role == "dept_admin" and current_user.department_id != sub.department_id:
        raise HTTPException(status_code=403, detail="Cross-department reassignment is not permitted.")
    officer = db.query(User).filter(User.id == payload.officer_id, User.department_id == sub.department_id, User.role == "officer").first()
    if not officer:
        raise HTTPException(status_code=404, detail="Officer not found in this sub-task's department.")
    sub.assigned_officer_id = officer.id
    notify_user(db, officer.id, f"Sub-task Assigned: {sub.grievance.tracking_id}", f"You have been assigned Step {sub.step_order}: {sub.title}.", grievance_id=sub.grievance_id)
    log_audit(db, current_user, "SUBTASK_ASSIGNED", "subtask", sub.id, {"officer_id": officer.id})
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/acknowledge")
def acknowledge_subtask(
    subtask_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if not can_manage_subtask_dept(current_user, sub):
        raise HTTPException(status_code=403, detail="Unauthorized for this departmental task.")
    sub.acknowledged_at = datetime.now(timezone.utc)
    log_audit(db, current_user, "SUBTASK_ACKNOWLEDGED", "subtask", sub.id, {"task_code": sub.task_code})
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/accept")
def accept_subtask(
    subtask_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if not can_manage_subtask_dept(current_user, sub):
        raise HTTPException(status_code=403, detail="Unauthorized for this departmental task.")
    if sub.status == "BLOCKED_BY_DEPENDENCY":
        raise HTTPException(status_code=400, detail="Cannot accept a task blocked by dependency.")
    now = datetime.now(timezone.utc)
    if not sub.acknowledged_at:
        sub.acknowledged_at = now
    sub.accepted_at = now
    if sub.status == "PENDING":
        sub.status = "IN_PROGRESS"
    db.add(StatusHistory(grievance_id=sub.grievance_id, subtask_id=sub.id, old_status="PENDING", new_status=sub.status, changed_by_id=current_user.id, note=f"Accepted task {sub.task_code} ({sub.department.name if sub.department else ''})."))
    log_audit(db, current_user, "SUBTASK_ACCEPTED", "subtask", sub.id, {"task_code": sub.task_code})
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.patch("/subtasks/{subtask_id}/deadline")
def update_subtask_deadline(
    subtask_id: int,
    payload: SubtaskDeadlineRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only administrators can modify task deadlines.")
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if current_user.role == "dept_admin" and current_user.department_id != sub.department_id:
        raise HTTPException(status_code=403, detail="Cross-department deadline changes are not allowed.")
    old_due = sub.sla_due_at.isoformat() if sub.sla_due_at else ""
    sub.sla_due_at = payload.sla_due_at
    db.add(StatusHistory(grievance_id=sub.grievance_id, subtask_id=sub.id, old_status=sub.status, new_status=sub.status, changed_by_id=current_user.id, note=f"Deadline updated on {sub.task_code}: {payload.reason.strip()}"))
    log_audit(db, current_user, "SUBTASK_DEADLINE_UPDATED", "subtask", sub.id, {"old": old_due, "new": payload.sla_due_at.isoformat(), "reason": payload.reason.strip()}, get_client_ip(request))
    db.commit()
    db.refresh(sub)
    emit_realtime_event("subtask_updated", {"grievance_id": sub.grievance_id, "subtask_id": sub.id})
    return serialize_subtask(sub)


@router.post("/subtasks/{subtask_id}/remove")
def remove_subtask_assignment(
    subtask_id: int,
    payload: SubtaskRemoveRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only Super Admin can remove an incorrect departmental task assignment.")
    sub = db.query(GrievanceSubtask).filter(GrievanceSubtask.id == subtask_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Sub-task not found.")
    if sub.is_primary:
        raise HTTPException(status_code=400, detail="Cannot remove the Lead Nodal primary task; reassign the parent complaint instead.")
    gid = sub.grievance_id
    tcode = sub.task_code
    dname = sub.department.name if sub.department else ""
    # Re-link any children pointing to removed subtask
    for child in db.query(GrievanceSubtask).filter(GrievanceSubtask.depends_on_subtask_id == sub.id).all():
        child.depends_on_subtask_id = sub.depends_on_subtask_id
    db.add(StatusHistory(grievance_id=gid, old_status="", new_status="TASK_REMOVED", changed_by_id=current_user.id, note=f"Removed incorrect assignment {tcode} ({dname}): {payload.reason.strip()}"))
    log_audit(db, current_user, "SUBTASK_REMOVED", "grievance", gid, {"task_code": tcode, "dept": dname, "reason": payload.reason.strip()}, get_client_ip(request))
    db.delete(sub)
    db.commit()
    return {"ok": True, "removed_task_code": tcode}
