export type UserRole = 'citizen' | 'officer' | 'dept_admin' | 'super_admin';

export interface User {
  id: number;
  full_name: string;
  officer_id?: string | null;
  email: string;
  phone: string;
  role: UserRole;
  department_id: number | null;
  department_name: string | null;
  department_slug?: string | null;
  state: string;
  district: string;
  mandal: string;
  ward: string;
  preferred_lang: string;
  is_verified: boolean;
  email_verified?: boolean;
  phone_verified?: boolean;
  is_active: boolean;
  is_demo: boolean;
  created_at?: string;
}

export interface Department {
  id: number;
  name: string;
  slug: string;
  code: string;
  description: string;
  default_sla_hours: number;
  is_active: boolean;
}

export interface DemoAccount {
  full_name: string;
  email: string;
  password_hint: string;
  role: UserRole;
  department_name: string | null;
  department_slug: string | null;
  ward: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
  redirect_path?: string | null;
  demo_otp?: string | null;
  otp_delivery_mode?: string | null;
}

export interface EvidenceSignal {
  source: 'text' | 'voice' | 'audio' | 'image' | 'video' | 'location';
  clue: string;
  matched_sector: string;
}

export interface AdditionalSectorPlan {
  sector: string;
  department_id?: number | null;
  role: string;
  task: string;
  is_conditional: boolean;
  condition_question: string;
  depends_on_step?: number | null;
  step_order: number;
  rule?: string;
}

export interface MatchedOfficer {
  officer_id: number;
  full_name: string;
  department_id: number;
  department_name: string;
  jurisdiction: string;
  active_load: number;
  reason: string;
}

export interface DuplicateCandidate {
  grievance_id: number;
  tracking_id: string;
  title: string;
  status: string;
  category: string;
  similarity_pct: number;
  geo_distance_km?: number | null;
  time_diff_hours?: number | null;
  reason: string;
}

export interface MultimodalAnalyzeResponse {
  detected_issue: string;
  primary_sector: string;
  primary_department_id?: number | null;
  additional_sectors: AdditionalSectorPlan[];
  is_multi_dept: boolean;
  confidence_score: number;
  verify_ai_badge: boolean;
  evidence_signals: EvidenceSignal[];
  conflict_alert: string;
  matched_officers: MatchedOfficer[];
  priority: string;
  urgency_factors: string[];
  sentiment: string;
  sentiment_note: string;
  duplicates: DuplicateCandidate[];
  completeness: { score: number; missing_details: string[] };
  translated_text: string;
  summary: string;
  spam_risk: number;
  analysis_mode: 'live_llm' | 'local_ml' | 'demo_rules';
  vision_mode: 'live_vision' | 'ocr_only' | 'fallback';
  analysis_id?: number | null;
}

export interface Subtask {
  id: number;
  grievance_id: number;
  task_code: string;
  department_id: number;
  department_name: string;
  assigned_officer_id?: number | null;
  assigned_officer_name?: string | null;
  step_order: number;
  title: string;
  description: string;
  is_primary: boolean;
  is_conditional: boolean;
  depends_on_subtask_id?: number | null;
  condition_question: string;
  condition_answer?: 'YES' | 'NO' | null;
  status: string;
  acknowledged_at?: string | null;
  accepted_at?: string | null;
  sla_due_at?: string | null;
  is_overdue: boolean;
  completion_notes: string;
  completed_at?: string | null;
  waive_reason: string;
  updated_at?: string | null;
}

export interface StatusHistoryItem {
  id: number;
  subtask_id?: number | null;
  old_status: string;
  new_status: string;
  changed_by_name: string;
  changed_by_role: string;
  note: string;
  created_at: string;
}

export interface RemarkItem {
  id: number;
  author_name: string;
  author_role: string;
  department_name?: string | null;
  visibility: 'citizen' | 'internal' | 'inter_dept';
  content: string;
  created_at: string;
}

export interface AttachmentItem {
  id: number;
  file_type: 'image' | 'audio' | 'video' | 'pdf';
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  extracted_text: string;
  is_proof: boolean;
  download_url: string;
  created_at?: string;
}

export interface GrievanceSummary {
  id: number;
  tracking_id: string;
  title: string;
  description?: string;
  voice_transcript?: string;
  category: string;
  primary_department_id: number;
  primary_department_name: string;
  assigned_officer_id?: number | null;
  assigned_officer_name?: string | null;
  citizen_name?: string;
  citizen_contact?: string;
  priority: string;
  status: string;
  state: string;
  district: string;
  mandal?: string;
  ward: string;
  latitude?: number | null;
  longitude?: number | null;
  is_multi_dept: boolean;
  subtask_depts?: string[];
  is_misrouted: boolean;
  verify_ai_badge: boolean;
  spam_risk: number;
  is_overdue: boolean;
  acknowledged_at?: string | null;
  accepted_at?: string | null;
  external_portal_ref?: string;
  external_integration_status?: string;
  sla_due_at?: string | null;
  created_at: string;
  updated_at: string;
  subtask_count: number;
  open_subtask_count: number;
  attachment_counts?: { image: number; audio: number; video?: number; pdf: number; total: number };
  next_action_hint: string;
  subtasks_preview?: Array<{
    id: number;
    task_code: string;
    step_order: number;
    department_name: string;
    status: string;
    assigned_officer_name?: string | null;
    is_overdue: boolean;
  }>;
}

export interface GrievanceDetail extends GrievanceSummary {
  description: string;
  voice_transcript: string;
  original_language: string;
  translated_text: string;
  summary: string;
  mandal: string;
  address_text: string;
  citizen_name: string;
  citizen_email_masked: string;
  citizen_phone_masked?: string;
  misrouted_note: string;
  reassign_requested_reason: string;
  resolution_notes: string;
  resolved_at?: string | null;
  reopened_count: number;
  is_synthetic: boolean;
  subtasks: Subtask[];
  history: StatusHistoryItem[];
  remarks: RemarkItem[];
  attachments: AttachmentItem[];
  feedback?: { rating: number; comment: string; created_at: string } | null;
  latest_ai?: MultimodalAnalyzeResponse | null;
  escalations: Array<{
    id: number;
    subtask_id?: number | null;
    level: number;
    escalated_to_role: string;
    reason: string;
    status: string;
    created_at: string;
  }>;
}

export interface NotificationItem {
  id: number;
  grievance_id?: number | null;
  channel: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export const LANGUAGES = [
  { code: 'en', label: 'English', speech: 'en-IN' },
  { code: 'hi', label: 'हिन्दी (Hindi)', speech: 'hi-IN' },
  { code: 'te', label: 'తెలుగు (Telugu)', speech: 'te-IN' },
  { code: 'ta', label: 'தமிழ் (Tamil)', speech: 'ta-IN' },
  { code: 'kn', label: 'ಕನ್ನಡ (Kannada)', speech: 'kn-IN' },
  { code: 'ml', label: 'മലയാളം (Malayalam)', speech: 'ml-IN' },
  { code: 'bn', label: 'বাংলা (Bengali)', speech: 'bn-IN' },
];

export const INDIAN_STATES = [
  'Andhra Pradesh',
  'Arunachal Pradesh',
  'Assam',
  'Bihar',
  'Chhattisgarh',
  'Goa',
  'Gujarat',
  'Haryana',
  'Himachal Pradesh',
  'Jharkhand',
  'Karnataka',
  'Kerala',
  'Madhya Pradesh',
  'Maharashtra',
  'Manipur',
  'Meghalaya',
  'Mizoram',
  'Nagaland',
  'Odisha',
  'Punjab',
  'Rajasthan',
  'Sikkim',
  'Tamil Nadu',
  'Telangana',
  'Tripura',
  'Uttar Pradesh',
  'Uttarakhand',
  'West Bengal',
  'Andaman and Nicobar Islands',
  'Chandigarh',
  'Dadra and Nagar Haveli and Daman and Diu',
  'Delhi',
  'Jammu and Kashmir',
  'Ladakh',
  'Lakshadweep',
  'Puducherry',
];
