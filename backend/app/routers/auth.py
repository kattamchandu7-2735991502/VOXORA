from __future__ import annotations

import random
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import (
    check_login_rate_limit,
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    verify_password,
)
from ..config import settings
from ..database import get_db
from ..models import Department, Notification, OtpCode, User
from ..roster import generate_next_officer_id, normalize_officer_id
from ..schemas import (
    DemoAccountOut,
    ForgotPasswordRequest,
    LoginRequest,
    OfficerLoginRequest,
    OTPVerifyRequest,
    PhoneOTPVerifyRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from ..services import log_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _get_redirect_path(user: User) -> str:
    if user.role == "citizen":
        return "/citizen"
    if user.role == "super_admin":
        return "/gov/admin"
    if user.department and user.department.slug:
        return f"/gov/dept/{user.department.slug}"
    return "/gov"


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        officer_id=user.officer_id,
        email=user.email,
        phone=user.phone,
        role=user.role,
        department_id=user.department_id,
        department_name=user.department.name if user.department else None,
        department_slug=user.department.slug if user.department else None,
        state=user.state,
        district=user.district,
        mandal=user.mandal,
        ward=user.ward,
        preferred_lang=user.preferred_lang,
        is_verified=user.is_verified,
        email_verified=bool(getattr(user, "email_verified", False)),
        phone_verified=bool(getattr(user, "phone_verified", False)),
        is_active=user.is_active,
        is_demo=user.is_demo,
        created_at=user.created_at,
    )


COMMON_DOMAIN_TYPOS = {
    "gamil.com": "gmail.com",
    "gmial.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmaill.com": "gmail.com",
    "gmail.con": "gmail.com",
    "gmail.co": "gmail.com",
    "gmail.cm": "gmail.com",
    "gmail.om": "gmail.com",
    "gamil.in": "gmail.com",
    "yaho.com": "yahoo.com",
    "yahoo.con": "yahoo.com",
    "yhoo.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "outlook.con": "outlook.com",
    "hotmal.com": "hotmail.com",
    "hotmial.com": "hotmail.com",
    "iclod.com": "icloud.com",
    "icoud.com": "icloud.com",
    "redifmail.com": "rediffmail.com",
}


MAJOR_EMAIL_DOMAINS = [
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "icloud.com",
    "rediffmail.com",
    "protonmail.com",
    "proton.me",
    "zoho.com",
    "aol.com",
    "msn.com",
]


def _damerau_levenshtein(a: str, b: str) -> int:
    """Edit distance where adjacent character swaps (e.g. 'am' <-> 'ma') count as 1 edit."""
    la, lb = len(a), len(b)
    dp = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        dp[i][0] = i
    for j in range(lb + 1):
        dp[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                dp[i][j] = min(dp[i][j], dp[i - 2][j - 2] + 1)
    return dp[la][lb]


def _suggest_typo_domain(domain: str) -> str | None:
    import re
    from difflib import SequenceMatcher

    if domain in MAJOR_EMAIL_DOMAINS:
        return None
    if domain in {"yahoo.co.in", "hotmail.co.in", "outlook.in", "live.in", "googlemail.com"}:
        return None
    if domain in COMMON_DOMAIN_TYPOS:
        return COMMON_DOMAIN_TYPOS[domain]

    stem = domain.split(".")[0]
    collapsed_stem = re.sub(r"(.)\1+", r"\1", stem)
    for real in MAJOR_EMAIL_DOMAINS:
        real_stem = real.split(".")[0]
        collapsed_real = re.sub(r"(.)\1+", r"\1", real_stem)
        # Same provider stem with wrong TLD (e.g. gmail.co, gmail.xyz, gmail.comm)
        if stem == real_stem and domain != real:
            return real
        # Transposition + extra/repeated letter (e.g. gamill.com, gmaail.com, gmailll.com)
        if _damerau_levenshtein(domain, real) <= 2:
            return real
        if _damerau_levenshtein(collapsed_stem, collapsed_real) <= 1 and len(stem) >= 3:
            return real
        # High fuzzy similarity on the provider stem
        if len(real_stem) >= 4 and (
            SequenceMatcher(None, stem, real_stem).ratio() >= 0.72
            or SequenceMatcher(None, collapsed_stem, collapsed_real).ratio() >= 0.78
        ):
            return real
    return None


def _validate_deliverable_email(email: str) -> None:
    """Reject malformed emails, ANY typo near major providers (fuzzy edit distance),
    and (when SMTP is active) non-existent DNS/MX domains."""
    import re
    import socket
    import subprocess

    cleaned = (email or "").strip().lower()
    if not re.match(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", cleaned) or ".." in cleaned:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    domain = cleaned.split("@", 1)[1]
    suggested = _suggest_typo_domain(domain)
    if suggested:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid email domain '@{domain}'. Did you mean '@{suggested}'?",
        )
    if not settings.has_smtp:
        return
    # Verify real domain MX / DNS records before attempting SMTP send
    try:
        proc = subprocess.run(
            ["nslookup", "-type=mx", domain],
            capture_output=True,
            text=True,
            timeout=5,
        )
        combined = f"{proc.stdout}\n{proc.stderr}".lower()
        if "non-existent domain" in combined or "nxdomain" in combined or "can't find" in combined:
            raise HTTPException(
                status_code=400,
                detail=f"Email domain '@{domain}' does not exist. Please check your email address.",
            )
        if "mail exchanger" not in combined and "mx preference" not in combined:
            # Fallback check: verify domain resolves at all
            try:
                socket.getaddrinfo(domain, None)
            except socket.gaierror:
                raise HTTPException(
                    status_code=400,
                    detail=f"Email domain '@{domain}' cannot receive emails. Please enter a correct email.",
                )
    except HTTPException:
        raise
    except Exception:
        # If nslookup binary is unavailable, fall back to socket DNS lookup
        try:
            socket.getaddrinfo(domain, None)
        except socket.gaierror:
            raise HTTPException(
                status_code=400,
                detail=f"Email domain '@{domain}' does not exist. Please enter a correct email.",
            )


def _issue_otp(db: Session, email: str, purpose: str) -> tuple[str, str]:
    code = f"{random.randint(100000, 999999)}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.add(OtpCode(email=email, purpose=purpose, code=code, expires_at=expires, used=False))
    db.commit()

    if settings.has_smtp:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"VOXORA {purpose.title()} Code"
            msg["From"] = settings.SMTP_FROM
            msg["To"] = email
            msg.set_content(f"Your VOXORA one-time code is: {code}. It expires in 15 minutes.")
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as s:
                s.starttls()
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                s.send_message(msg)
            return code, "smtp_email"
        except Exception:
            pass
    return code, "demo_banner"


def _normalize_phone_e164(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) > 10:
        return f"+{digits}"
    return ""


def _issue_sms_otp(db: Session, phone_raw: str, purpose: str = "verify_phone") -> tuple[str, str]:
    import base64
    import urllib.parse
    import urllib.request

    phone_e164 = _normalize_phone_e164(phone_raw)
    if not phone_e164:
        raise HTTPException(status_code=400, detail="Please enter a valid 10-digit phone number.")

    code = f"{random.randint(100000, 999999)}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    # Reuse OtpCode.email column as target identifier for SMS records
    db.add(OtpCode(email=f"phone:{phone_e164[-10:]}", purpose=purpose, code=code, expires_at=expires, used=False))
    db.commit()

    if settings.has_sms and settings.SMS_PROVIDER == "twilio":
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
            data = urllib.parse.urlencode({
                "To": phone_e164,
                "From": settings.TWILIO_FROM_NUMBER,
                "Body": f"Your VOXORA verification code is {code}. It expires in 15 minutes.",
            }).encode("utf-8")
            auth_str = f"{settings.TWILIO_ACCOUNT_SID}:{settings.TWILIO_AUTH_TOKEN}".encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={
                    "Authorization": f"Basic {base64.b64encode(auth_str).decode('ascii')}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                if 200 <= resp.status < 300:
                    return code, "twilio_sms"
        except Exception:
            pass
    return code, "demo_banner"


@router.get("/demo-accounts", response_model=list[DemoAccountOut])
def list_demo_accounts(db: Session = Depends(get_db)):
    if not settings.DEMO_MODE:
        return []
    users = (
        db.query(User)
        .filter(User.is_demo.is_(True), User.is_active.is_(True))
        .order_by(User.role, User.department_id, User.id)
        .all()
    )
    pw_map = {
        "citizen": "Citizen@123",
        "super_admin": "Super@123",
        "dept_admin": "Admin@123",
        "officer": "Officer@123",
    }
    return [
        DemoAccountOut(
            full_name=u.full_name,
            email=u.email,
            password_hint=pw_map.get(u.role, "Officer@123"),
            role=u.role,
            department_name=u.department.name if u.department else None,
            department_slug=u.department.slug if u.department else None,
            ward=u.ward,
        )
        for u in users
    ]


@router.get("/config")
def auth_config():
    return {
        "demo_mode": settings.DEMO_MODE,
        "smtp_configured": settings.has_smtp,
        "sms_configured": settings.has_sms,
        "firebase_phone_configured": settings.has_firebase_phone,
        "sms_provider": (
            "firebase"
            if settings.has_firebase_phone
            else settings.SMS_PROVIDER
            if settings.has_sms
            else "none"
        ),
        "google_oauth_configured": bool(settings.GOOGLE_CLIENT_ID),
        "live_llm_configured": settings.has_live_llm,
    }


@router.post("/pre-register/send-email-otp")
def pre_register_send_email_otp(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    check_login_rate_limit(f"pre_email:{ip}:{payload.email}")
    _validate_deliverable_email(payload.email)
    if db.query(User.id).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    code, delivery = _issue_otp(db, payload.email, "pre_verify_email")
    return {
        "sent": True,
        "delivery_mode": delivery,
        "demo_otp": code if delivery == "demo_banner" else None,
        "message": (
            f"Verification code sent to {payload.email}."
            if delivery == "smtp_email"
            else "SMTP is not configured. Use the Demo OTP shown below (no real email sent)."
        ),
    }


@router.post("/pre-register/verify-email-otp")
def pre_register_verify_email_otp(payload: OTPVerifyRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(
            OtpCode.email == payload.email,
            OtpCode.purpose == "pre_verify_email",
            OtpCode.used.is_(False),
        )
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid email verification code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Verification code has expired.")
    rec.used = True
    # Record short-lived proof marker (valid 30 mins)
    db.add(
        OtpCode(
            email=payload.email,
            purpose="pre_verified_email",
            code="OK",
            expires_at=now + timedelta(minutes=30),
            used=False,
        )
    )
    db.commit()
    return {"verified": True, "message": "Email verified successfully."}


@router.post("/pre-register/send-phone-otp")
def pre_register_send_phone_otp(payload: dict, request: Request, db: Session = Depends(get_db)):
    raw_phone = str(payload.get("phone", "")).strip()
    digits = "".join(ch for ch in raw_phone if ch.isdigit())
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Please enter a valid 10-digit phone number.")
    last10 = digits[-10:]
    ip = get_client_ip(request)
    check_login_rate_limit(f"pre_phone:{ip}:{last10}")
    if db.query(User.id).filter(User.phone.endswith(last10)).first():
        raise HTTPException(status_code=409, detail="An account with this phone number already exists.")
    code, delivery = _issue_sms_otp(db, last10, "pre_verify_phone")
    return {
        "sent": True,
        "delivery_mode": delivery,
        "demo_otp": code if delivery == "demo_banner" else None,
        "message": (
            "Verification code sent via SMS."
            if delivery == "twilio_sms"
            else "Twilio SMS is not configured in .env. Use the Demo OTP shown below (no real SMS sent)."
        ),
    }


def _verify_firebase_phone_id_token(id_token: str) -> str:
    """Cryptographically verify a Firebase RS256 ID token against Google's official JWKS
    and return the verified phone number (requires only FIREBASE_PROJECT_ID)."""
    import jwt as pyjwt

    if not settings.has_firebase_phone:
        raise HTTPException(
            status_code=503,
            detail="Firebase Phone Verification is not configured on the backend (set FIREBASE_PROJECT_ID in .env).",
        )
    jwks_url = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
    try:
        jwk_client = pyjwt.PyJWKClient(jwks_url, cache_keys=True)
        signing_key = jwk_client.get_signing_key_from_jwt(id_token)
        claims = pyjwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.FIREBASE_PROJECT_ID,
            issuer=f"https://securetoken.google.com/{settings.FIREBASE_PROJECT_ID}",
        )
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired Firebase phone verification token.")

    phone_number = str(claims.get("phone_number") or "").strip()
    if not phone_number:
        raise HTTPException(status_code=400, detail="Firebase token does not contain a verified phone number.")
    return phone_number


@router.post("/pre-register/verify-firebase-phone")
def pre_register_verify_firebase_phone(payload: dict, db: Session = Depends(get_db)):
    id_token = str(payload.get("id_token") or "").strip()
    if not id_token:
        raise HTTPException(status_code=400, detail="Missing Firebase ID token.")
    verified_phone = _verify_firebase_phone_id_token(id_token)
    digits = "".join(ch for ch in verified_phone if ch.isdigit())
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Verified phone number is invalid.")
    last10 = digits[-10:]
    if db.query(User.id).filter(User.phone.endswith(last10)).first():
        raise HTTPException(status_code=409, detail="An account with this phone number already exists.")
    now = datetime.now(timezone.utc)
    db.add(
        OtpCode(
            email=f"phone:{last10}",
            purpose="pre_verified_phone",
            code="FIREBASE",
            expires_at=now + timedelta(minutes=30),
            used=False,
        )
    )
    db.commit()
    return {"verified": True, "phone_number": verified_phone, "message": "Phone number verified via Firebase."}


@router.post("/verify-firebase-phone")
def verify_firebase_phone(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    id_token = str(payload.get("id_token") or "").strip()
    if not id_token:
        raise HTTPException(status_code=400, detail="Missing Firebase ID token.")
    verified_phone = _verify_firebase_phone_id_token(id_token)
    digits = "".join(ch for ch in verified_phone if ch.isdigit())
    user_digits = "".join(ch for ch in (current_user.phone or "") if ch.isdigit())
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Verified phone number is invalid.")
    if user_digits and digits[-10:] != user_digits[-10:]:
        raise HTTPException(status_code=403, detail="Verified phone number does not match your profile phone number.")
    if not current_user.phone:
        current_user.phone = digits[-10:]
    current_user.phone_verified = True
    current_user.is_verified = bool(current_user.email_verified and current_user.phone_verified)
    log_audit(db, current_user, "PHONE_VERIFIED_FIREBASE", "user", current_user.id)
    db.commit()
    return {
        "verified": True,
        "phone_verified": True,
        "is_verified": current_user.is_verified,
        "phone_number": verified_phone,
        "message": "Phone number verified via Firebase.",
    }


@router.post("/pre-register/verify-phone-otp")
def pre_register_verify_phone_otp(payload: PhoneOTPVerifyRequest, db: Session = Depends(get_db)):
    digits = "".join(ch for ch in payload.phone if ch.isdigit())
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Please enter a valid 10-digit phone number.")
    last10 = digits[-10:]
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(
            OtpCode.email == f"phone:{last10}",
            OtpCode.purpose == "pre_verify_phone",
            OtpCode.used.is_(False),
        )
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid SMS verification code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="SMS code has expired.")
    rec.used = True
    db.add(
        OtpCode(
            email=f"phone:{last10}",
            purpose="pre_verified_phone",
            code="OK",
            expires_at=now + timedelta(minutes=30),
            used=False,
        )
    )
    db.commit()
    return {"verified": True, "message": "Phone number verified successfully."}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    _validate_deliverable_email(payload.email)
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    phone_digits = "".join(ch for ch in payload.phone if ch.isdigit())
    if phone_digits:
        if len(phone_digits) < 10:
            raise HTTPException(status_code=400, detail="Please enter a valid 10-digit phone number.")
        phone_last10 = phone_digits[-10:]
        existing_phone = db.query(User).filter(User.phone.endswith(phone_last10)).first()
        if existing_phone:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this phone number already exists.",
            )

    now = datetime.now(timezone.utc)
    em_mark = (
        db.query(OtpCode)
        .filter(OtpCode.email == payload.email, OtpCode.purpose == "pre_verified_email", OtpCode.used.is_(False))
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    em_ok = bool(em_mark and (em_mark.expires_at if em_mark.expires_at.tzinfo else em_mark.expires_at.replace(tzinfo=timezone.utc)) >= now)

    ph_mark = None
    ph_ok = False
    if phone_digits:
        ph_mark = (
            db.query(OtpCode)
            .filter(OtpCode.email == f"phone:{phone_digits[-10:]}", OtpCode.purpose == "pre_verified_phone", OtpCode.used.is_(False))
            .order_by(OtpCode.created_at.desc())
            .first()
        )
        ph_ok = bool(ph_mark and (ph_mark.expires_at if ph_mark.expires_at.tzinfo else ph_mark.expires_at.replace(tzinfo=timezone.utc)) >= now)

    if em_mark and em_ok:
        em_mark.used = True
    if ph_mark and ph_ok:
        ph_mark.used = True

    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role="citizen",
        state=payload.state.strip() or "Telangana",
        district=payload.district.strip() or "Hyderabad",
        mandal=payload.mandal.strip(),
        ward=payload.ward.strip(),
        preferred_lang=payload.preferred_lang or "en",
        email_verified=em_ok,
        phone_verified=ph_ok,
        is_verified=bool(em_ok and (not phone_digits or ph_ok)),
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    code, delivery = (None, "already_verified") if em_ok else _issue_otp(db, user.email, "verify")
    db.add(
        Notification(
            user_id=user.id,
            channel="in_app",
            title="Welcome to VOXORA",
            message=(
                "Your verified account is ready."
                if user.is_verified
                else "Your account is ready. Verify your email/phone anytime from Profile."
            ),
        )
    )
    log_audit(db, user, "USER_REGISTERED", "user", user.id, {"role": "citizen", "email_verified": em_ok, "phone_verified": ph_ok}, get_client_ip(request))
    db.commit()

    token = create_access_token(user.id, user.role, user.department_id)
    return TokenResponse(
        access_token=token,
        user=_to_user_out(user),
        demo_otp=code if delivery == "demo_banner" else None,
        otp_delivery_mode=delivery,
    )


@router.post("/register-gov", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_gov(payload: dict, request: Request, db: Session = Depends(get_db)):
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    full_name = str(payload.get("full_name", "")).strip()
    dept_id = payload.get("department_id")

    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid official email address.")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if len(full_name) < 2:
        raise HTTPException(status_code=400, detail="Full name is required.")
    if not dept_id:
        raise HTTPException(status_code=400, detail="Please select your department.")

    dept = db.query(Department).filter(Department.id == int(dept_id), Department.is_active.is_(True)).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Selected department not found.")

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    off_id = generate_next_officer_id(db, dept, "officer")
    user = User(
        full_name=full_name,
        officer_id=off_id,
        email=email,
        phone=str(payload.get("phone", "")).strip(),
        password_hash=hash_password(password),
        role="officer",
        department_id=dept.id,
        state=str(payload.get("state", "Telangana")).strip() or "Telangana",
        district=str(payload.get("district", "Hyderabad")).strip() or "Hyderabad",
        mandal=str(payload.get("mandal", "")).strip(),
        ward=str(payload.get("ward", "")).strip(),
        preferred_lang="en",
        is_verified=True,
        is_active=True,
        is_demo=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    db.add(
        Notification(
            user_id=user.id,
            channel="in_app",
            title=f"Welcome to {dept.name}",
            message=f"Your Officer ID is {user.officer_id}. Use it to sign in to your department dashboard.",
        )
    )
    log_audit(db, user, "GOV_USER_REGISTERED", "user", user.id, {"department": dept.name, "officer_id": user.officer_id}, get_client_ip(request))
    db.commit()

    token = create_access_token(user.id, user.role, user.department_id, user.officer_id, dept.slug)
    return TokenResponse(access_token=token, user=_to_user_out(user), redirect_path=_get_redirect_path(user))


@router.post("/officer-login", response_model=TokenResponse)
def officer_login(payload: OfficerLoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate a government officer, dept admin, or super admin using Officer ID and password."""
    ip = get_client_ip(request)
    oid = normalize_officer_id(payload.officer_id)
    check_login_rate_limit(f"{ip}:{oid}")

    user = db.query(User).filter(User.officer_id == oid).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, None, "OFFICER_LOGIN_FAILED", "user", oid[:6] + "***", {}, ip)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Officer ID or password.",
        )
    if not user.is_active:
        log_audit(db, user, "OFFICER_LOGIN_DISABLED", "user", user.id, {"officer_id": oid}, ip)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Contact your administrator.",
        )
    if user.role == "citizen":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please use the Citizen portal to sign in.",
        )

    dept_slug = user.department.slug if user.department else None
    token = create_access_token(user.id, user.role, user.department_id, user.officer_id, dept_slug)
    log_audit(db, user, "OFFICER_LOGIN_SUCCESS", "user", user.id, {"officer_id": oid, "role": user.role, "dept": dept_slug}, ip)
    db.commit()
    return TokenResponse(
        access_token=token,
        user=_to_user_out(user),
        redirect_path=_get_redirect_path(user),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    import re as _re

    ip = get_client_ip(request)
    raw_id = (payload.identifier or payload.email or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Please enter your email or phone number.")
    check_login_rate_limit(f"{ip}:{raw_id.lower()}")

    if "@" in raw_id:
        user = db.query(User).filter(User.email == raw_id.lower()).first()
    else:
        digits = _re.sub(r"\D", "", raw_id)
        if len(digits) < 10:
            raise HTTPException(status_code=401, detail="Invalid email/phone or password.")
        user = db.query(User).filter(User.phone.endswith(digits[-10:])).first()

    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, None, "LOGIN_FAILED", "user", raw_id[:6] + "***", {}, ip)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/phone or password.",
        )
    if not user.is_active:
        log_audit(db, user, "LOGIN_DISABLED", "user", user.id, {}, ip)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled. Contact your administrator.",
        )

    dept_slug = user.department.slug if user.department else None
    token = create_access_token(user.id, user.role, user.department_id, user.officer_id, dept_slug)
    log_audit(db, user, "LOGIN_SUCCESS", "user", user.id, {"role": user.role}, ip)
    db.commit()
    return TokenResponse(
        access_token=token,
        user=_to_user_out(user),
        redirect_path=_get_redirect_path(user),
    )


@router.post("/verify-otp")
def verify_otp(payload: OTPVerifyRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(OtpCode.email == payload.email, OtpCode.purpose == "verify", OtpCode.used.is_(False))
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid verification code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Verification code has expired.")
    rec.used = True
    user = db.query(User).filter(User.email == payload.email).first()
    if user:
        user.email_verified = True
        user.is_verified = True
    db.commit()
    return {"verified": True, "message": "Email verified successfully."}


@router.post("/send-email-otp")
def send_email_otp(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    check_login_rate_limit(f"email_otp:{ip}:{current_user.id}")
    _validate_deliverable_email(current_user.email)
    code, delivery = _issue_otp(db, current_user.email, "verify_email")
    return {
        "sent": True,
        "delivery_mode": delivery,
        "demo_otp": code if delivery == "demo_banner" else None,
        "message": (
            f"Verification code sent to {current_user.email}."
            if delivery == "smtp_email"
            else "SMTP is not configured in .env. Use the Demo OTP shown below (no real email was sent)."
        ),
    }


@router.post("/verify-email-otp")
def verify_email_otp(
    payload: OTPVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.email.lower() != current_user.email.lower():
        raise HTTPException(status_code=403, detail="Email does not match your account.")
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(
            OtpCode.email == current_user.email,
            OtpCode.purpose.in_(["verify_email", "verify"]),
            OtpCode.used.is_(False),
        )
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid email verification code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Verification code has expired.")
    rec.used = True
    current_user.email_verified = True
    current_user.is_verified = bool(current_user.email_verified and (not current_user.phone or current_user.phone_verified))
    log_audit(db, current_user, "EMAIL_VERIFIED", "user", current_user.id)
    db.commit()
    return {"verified": True, "email_verified": True, "is_verified": current_user.is_verified, "message": "Email verified successfully."}


@router.post("/send-phone-otp")
def send_phone_otp(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.phone or len("".join(ch for ch in current_user.phone if ch.isdigit())) < 10:
        raise HTTPException(status_code=400, detail="Add a valid 10-digit phone number to your profile first.")
    ip = get_client_ip(request)
    check_login_rate_limit(f"phone_otp:{ip}:{current_user.id}")
    code, delivery = _issue_sms_otp(db, current_user.phone, "verify_phone")
    return {
        "sent": True,
        "delivery_mode": delivery,
        "demo_otp": code if delivery == "demo_banner" else None,
        "message": (
            "Verification code sent via SMS."
            if delivery == "twilio_sms"
            else "SMS provider (Twilio) is not configured in .env. Use the Demo OTP shown below (no real SMS was sent)."
        ),
    }


@router.post("/verify-phone-otp")
def verify_phone_otp(
    payload: PhoneOTPVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    digits = "".join(ch for ch in payload.phone if ch.isdigit())
    user_digits = "".join(ch for ch in (current_user.phone or "") if ch.isdigit())
    if len(digits) < 10 or digits[-10:] != user_digits[-10:]:
        raise HTTPException(status_code=403, detail="Phone number does not match your account.")
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(
            OtpCode.email == f"phone:{digits[-10:]}",
            OtpCode.purpose == "verify_phone",
            OtpCode.used.is_(False),
        )
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid SMS verification code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="SMS code has expired.")
    rec.used = True
    current_user.phone_verified = True
    current_user.is_verified = bool(current_user.email_verified and current_user.phone_verified)
    log_audit(db, current_user, "PHONE_VERIFIED", "user", current_user.id)
    db.commit()
    return {"verified": True, "phone_verified": True, "is_verified": current_user.is_verified, "message": "Phone number verified successfully."}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email, User.is_active.is_(True)).first()
    if not user:
        return {
            "message": "If an account exists for that email, a reset code has been generated.",
            "delivery_mode": "smtp_email" if settings.has_smtp else "demo_banner",
            "demo_otp": None,
        }
    code, delivery = _issue_otp(db, user.email, "reset")
    return {
        "message": (
            "Password reset OTP sent via email."
            if delivery == "smtp_email"
            else "Demo Mode: SMTP is not configured. Use the demo OTP shown below (no real SMS/email was sent)."
        ),
        "delivery_mode": delivery,
        "demo_otp": code if delivery == "demo_banner" else None,
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rec = (
        db.query(OtpCode)
        .filter(OtpCode.email == payload.email, OtpCode.purpose == "reset", OtpCode.used.is_(False))
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not rec or rec.code != payload.code.strip():
        raise HTTPException(status_code=400, detail="Invalid or already used reset code.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Reset code has expired.")
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")
    user.password_hash = hash_password(payload.new_password)
    rec.used = True
    log_audit(db, user, "PASSWORD_RESET", "user", user.id)
    db.commit()
    return {"reset": True, "message": "Password updated. Please sign in with your new password."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field in ["full_name", "phone", "state", "district", "mandal", "ward", "preferred_lang"]:
        val = getattr(payload, field)
        if val is not None:
            cleaned = val.strip()
            if field == "phone" and cleaned != (current_user.phone or ""):
                current_user.phone_verified = False
                current_user.is_verified = False
            setattr(current_user, field, cleaned)
    log_audit(db, current_user, "PROFILE_UPDATED", "user", current_user.id)
    db.commit()
    db.refresh(current_user)
    return _to_user_out(current_user)


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    log_audit(db, current_user, "LOGOUT", "user", current_user.id, {}, get_client_ip(request))
    db.commit()
    return {"logged_out": True}
