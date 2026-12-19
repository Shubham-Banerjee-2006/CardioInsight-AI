export type Role = "USER" | "ADMIN";
export interface User {
  id: string; email: string; full_name: string; role: Role; email_verified: boolean; has_password: boolean;
  google_linked: boolean; store_assessments_consent: boolean; created_at: string; last_login_at: string | null;
}
/** What really happened to the verification email at sign-up (sent = accepted by the email provider). */
export type VerificationEmailStatus = "sent" | "failed" | "not_configured" | "console";
export type RegisteredUser = User & { verification_email?: VerificationEmailStatus };
export interface ResendResult { detail: string; delivery: "sent" | "console" | "already_verified" }
export interface FeatureMeta {
  label: string; type: "numeric" | "binary" | "nominal"; unit?: string; min?: number; max?: number; step?: number;
  values?: Record<string, string>; help: string;
}
export interface FormSchema { steps: { id: string; title: string; fields: string[] }[]; features: Record<string, FeatureMeta> }
export interface Contribution { feature: string; label: string; value_display: string; shap: number; direction: "increases" | "decreases" | "neutral"; sentence: string }
export interface Explanation { method: string; units: string; base_value: number; contributions: Contribution[]; note: string }
export interface Prediction {
  id: string | null; saved: boolean; created_at: string; probability: number; probability_display: string;
  prediction: number; prediction_label: string; threshold: number; model_version: string; model_name: string;
  inputs: Record<string, number>; explanation: Explanation; disclaimer: string; emergency_notice: string;
}
export interface AssessmentSummary { id: string; created_at: string; probability: number; prediction: number; prediction_label: string; model_version: string }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Stats {
  total_assessments: number; positive_outputs: number; average_probability: number | null; first_assessment_at: string | null;
  latest: Prediction | null; trend: { id: string; date: string; probability: number; prediction: number; model_version: string }[];
  frequency: { period: string; count: number }[];
  feature_contributions: { feature: string; label: string; mean_abs_contribution: number; mean_signed_contribution: number }[];
  trend_note: string;
}
export interface ApiErrorBody { detail: string; fields?: Record<string, string> }
