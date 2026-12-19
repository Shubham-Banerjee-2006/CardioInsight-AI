import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, XCircle } from "lucide-react";
import { Button, Card, EmergencyAlert, Field, TextInput } from "@/components/ui";
import { Logo } from "@/components/Logo";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, toFriendlyError } from "@/lib/api";
import type { ResendResult } from "@/lib/types";
import { emailRule, nameRule, passwordRules } from "@/lib/schema";

function Shell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-b from-navy-50 to-slate-50 px-4 py-10">
      <Link to="/" className="mb-6" aria-label="CardioInsight AI home"><Logo /></Link>
      <Card className="w-full max-w-md p-6 sm:p-8"><h1 className="text-2xl font-bold">{title}</h1>{subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}<div className="mt-6">{children}</div></Card>
    </div>
  );
}
const FormError = ({ msg }: { msg: string | null }) => msg ? <div role="alert" className="rounded-lg border border-danger-500/30 bg-danger-50 px-3 py-2 text-sm text-danger-700">{msg}</div> : null;

function GoogleButton() {
  return <a className="btn btn-secondary w-full" href="/api/auth/google/login"><svg width="18" height="18" viewBox="0 0 48 48" aria-hidden><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.5l6.7-6.7C35.7 2.4 30.2 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.8 6.1C12.3 13.5 17.7 9.5 24 9.5z" /><path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.5 5.8c4.4-4.1 7.1-10.1 7.1-17.5z" /><path fill="#FBBC05" d="M10.4 28.7A14.5 14.5 0 0 1 9.5 24c0-1.6.3-3.2.9-4.7l-7.8-6.1A24 24 0 0 0 0 24c0 3.9.9 7.5 2.6 10.8l7.8-6.1z" /><path fill="#34A853" d="M24 48c6.2 0 11.4-2 15.2-5.5l-7.5-5.8c-2.1 1.4-4.7 2.3-7.7 2.3-6.3 0-11.7-4-13.6-9.8l-7.8 6.1C6.5 42.6 14.6 48 24 48z" /></svg>Continue with Google</a>;
}
const Or = () => <div className="my-5 flex items-center gap-3 text-xs text-slate-400"><span className="h-px flex-1 bg-slate-200" />or<span className="h-px flex-1 bg-slate-200" /></div>;

const GOOGLE_ERRORS: Record<string, string> = {
  google_cancelled: "Google sign-in was cancelled. You can try again or use your email and password.",
  google_not_configured: "Google sign-in is not configured on this server yet. Use your email and password instead.",
  google_unavailable: "Google could not be reached. Please try again in a moment.",
  google_invalid_state: "The Google sign-in session expired or was invalid. Please try again.",
  google_expired: "That Google sign-in link expired or was already used. Please start again.",
  google_invalid_credentials: "Google sign-in is misconfigured on this server (Google rejected its client credentials). Use your email and password for now.",
  google_email_unverified: "Your Google account's email address is not verified, so it cannot be used to sign in.",
  account_disabled: "This account has been disabled.",
  google_failed: "Google sign-in failed. Please try again or use your email and password.",
};
const googleErrorMessage = (code: string | null) => (code ? GOOGLE_ERRORS[code] ?? GOOGLE_ERRORS.google_failed : null);

export function LoginPage() {
  const { login, user } = useAuth(); const nav = useNavigate(); const loc = useLocation(); const [sp] = useSearchParams();
  const { toast } = useToast();
  const [err, setErr] = useState<string | null>(googleErrorMessage(sp.get("error")));
  const [needsVerify, setNeedsVerify] = useState(false); const [resending, setResending] = useState(false);
  const { register, handleSubmit, getValues, formState: { errors, isSubmitting } } = useForm<{ email: string; password: string }>({
    resolver: zodResolver(z.object({ email: emailRule, password: z.string().min(1, "Enter your password") })) });
  const from = (loc.state as { from?: string } | null)?.from ?? "/dashboard";
  if (user) return <Navigate to={from} replace />;
  const submit = handleSubmit(async (v) => {
    setErr(null); setNeedsVerify(false);
    try { await login(v.email, v.password); nav(from, { replace: true }); }
    catch (e) { const fe = toFriendlyError(e); setErr(fe.message); setNeedsVerify(fe.code === "email_not_verified"); }
  });
  const resendVerification = async () => {
    setResending(true);
    try { const { data } = await api.post<{ detail: string }>("/auth/resend-verification/public", { email: getValues("email") }); toast("info", data.detail); }
    catch (e) { toast("error", toFriendlyError(e).message); }
    finally { setResending(false); }
  };
  return (
    <Shell title="Welcome back" subtitle="Sign in to your private account.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError msg={err} />
        {needsVerify && <Button type="button" variant="secondary" className="w-full" loading={resending} onClick={resendVerification}>Resend verification email</Button>}
        <Field label="Email" htmlFor="email" error={errors.email?.message}><TextInput id="email" type="email" autoComplete="email" invalid={!!errors.email} {...register("email")} /></Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}><TextInput id="password" type="password" autoComplete="current-password" invalid={!!errors.password} {...register("password")} /></Field>
        <div className="text-right text-sm"><Link className="font-medium text-teal-700 hover:underline" to="/forgot-password">Forgot password?</Link></div>
        <Button type="submit" className="w-full" loading={isSubmitting}>Sign in</Button>
      </form>
      <Or /><GoogleButton />
      <p className="mt-6 text-center text-sm text-slate-600">New here? <Link className="font-semibold text-teal-700 hover:underline" to="/register">Create an account</Link></p>
    </Shell>
  );
}

const regSchema = z.object({ full_name: nameRule, email: emailRule, password: passwordRules, confirm_password: z.string().min(1, "Confirm your password"), accept_terms: z.literal(true, { errorMap: () => ({ message: "You must accept the terms to continue" }) }) })
  .refine((v) => v.password === v.confirm_password, { path: ["confirm_password"], message: "Passwords do not match" });
export function RegisterPage() {
  const { register: signup, user } = useAuth(); const nav = useNavigate(); const { toast } = useToast(); const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<z.infer<typeof regSchema>>({ resolver: zodResolver(regSchema) });
  if (user) return <Navigate to="/dashboard" replace />;
  const submit = handleSubmit(async (v) => {
    setErr(null);
    try {
      const created = await signup(v);
      if (created.verification_email === "sent") toast("success", "Account created. We sent a verification link to your email.");
      else if (created.verification_email === "console") toast("info", "Account created. Development mode: no email provider is configured, so no verification email was sent.");
      else toast("info", "Account created, but we could not send the verification email. You can resend it from your dashboard.");
      nav("/dashboard", { replace: true });
    }
    catch (e) { const fe = toFriendlyError(e); Object.entries(fe.fields ?? {}).forEach(([k, m]) => ["email", "password", "confirm_password", "full_name", "accept_terms"].includes(k) && setError(k as "email", { message: m })); setErr(fe.message); }
  });
  return (
    <Shell title="Create your account" subtitle="Each account is private. Your assessments are visible only to you.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <FormError msg={err} />
        <Field label="Full name" htmlFor="full_name" error={errors.full_name?.message}><TextInput id="full_name" autoComplete="name" invalid={!!errors.full_name} {...register("full_name")} /></Field>
        <Field label="Email" htmlFor="email" error={errors.email?.message}><TextInput id="email" type="email" autoComplete="email" invalid={!!errors.email} {...register("email")} /></Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message} hint="At least 10 characters, with letters and numbers."><TextInput id="password" type="password" autoComplete="new-password" invalid={!!errors.password} {...register("password")} /></Field>
        <Field label="Confirm password" htmlFor="confirm_password" error={errors.confirm_password?.message}><TextInput id="confirm_password" type="password" autoComplete="new-password" invalid={!!errors.confirm_password} {...register("confirm_password")} /></Field>
        <div><label className="flex items-start gap-2 text-sm text-slate-700"><input type="checkbox" className="mt-1 h-4 w-4 rounded border-slate-300 text-teal-700" {...register("accept_terms")} />
          <span>I have read and accept the <Link className="font-medium text-teal-700 underline" to="/terms" target="_blank">Terms</Link>, <Link className="font-medium text-teal-700 underline" to="/privacy" target="_blank">Privacy Policy</Link> and <Link className="font-medium text-teal-700 underline" to="/disclaimer" target="_blank">Medical Disclaimer</Link>.</span></label>
          {errors.accept_terms && <p role="alert" className="mt-1 text-xs font-medium text-danger-600">{errors.accept_terms.message}</p>}</div>
        <Button type="submit" className="w-full" loading={isSubmitting}>Create account</Button>
      </form>
      <Or /><GoogleButton />
      <p className="mt-6 text-center text-sm text-slate-600">Already registered? <Link className="font-semibold text-teal-700 hover:underline" to="/login">Sign in</Link></p>
    </Shell>
  );
}

export function ForgotPasswordPage() {
  const [sent, setSent] = useState(false); const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<{ email: string }>({ resolver: zodResolver(z.object({ email: emailRule })) });
  const submit = handleSubmit(async (v) => { setErr(null); try { await api.post("/auth/forgot-password", v); setSent(true); } catch (e) { setErr(toFriendlyError(e).message); } });
  return (
    <Shell title="Reset your password" subtitle="Enter your email and we will send a reset link if an account exists.">
      {sent ? <div role="status" className="rounded-lg bg-mint-50 p-4 text-sm text-mint-700">If an account exists for that email, a reset link has been sent. The link expires in 30 minutes.</div> :
        <form onSubmit={submit} className="space-y-4" noValidate><FormError msg={err} />
          <Field label="Email" htmlFor="email" error={errors.email?.message}><TextInput id="email" type="email" autoComplete="email" invalid={!!errors.email} {...register("email")} /></Field>
          <Button type="submit" className="w-full" loading={isSubmitting}>Send reset link</Button></form>}
      <p className="mt-6 text-center text-sm"><Link className="font-semibold text-teal-700 hover:underline" to="/login">Back to sign in</Link></p>
    </Shell>
  );
}

export function ResetPasswordPage() {
  const [sp] = useSearchParams(); const token = sp.get("token") ?? ""; const nav = useNavigate(); const { toast } = useToast(); const [err, setErr] = useState<string | null>(null);
  const schema = z.object({ new_password: passwordRules, confirm: z.string() }).refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match" });
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const submit = handleSubmit(async (v) => { setErr(null); try { await api.post("/auth/reset-password", { token, new_password: v.new_password }); toast("success", "Password updated. Please sign in."); nav("/login"); } catch (e) { setErr(toFriendlyError(e).message); } });
  if (!token) return <Shell title="Invalid link"><p className="text-sm text-slate-600">This reset link is missing its token. <Link className="font-semibold text-teal-700" to="/forgot-password">Request a new one</Link>.</p></Shell>;
  return (
    <Shell title="Choose a new password">
      <form onSubmit={submit} className="space-y-4" noValidate><FormError msg={err} />
        <Field label="New password" htmlFor="new_password" error={errors.new_password?.message} hint="At least 10 characters, with letters and numbers."><TextInput id="new_password" type="password" autoComplete="new-password" invalid={!!errors.new_password} {...register("new_password")} /></Field>
        <Field label="Confirm new password" htmlFor="confirm" error={errors.confirm?.message}><TextInput id="confirm" type="password" autoComplete="new-password" invalid={!!errors.confirm} {...register("confirm")} /></Field>
        <Button type="submit" className="w-full" loading={isSubmitting}>Update password</Button></form>
    </Shell>
  );
}

export function VerifyEmailPage() {
  const [sp] = useSearchParams(); const token = sp.get("token") ?? ""; const { user, refreshUser } = useAuth(); const { toast } = useToast();
  const [state, setState] = useState<"loading" | "ok" | "fail">("loading"); const [msg, setMsg] = useState(""); const [code, setCode] = useState<string | undefined>();
  const [sending, setSending] = useState(false);
  const tried = useRef<string | null>(null);
  useEffect(() => {
    if (!token) { setState("fail"); setMsg("This verification link is missing its token."); return; }
    // A verification token is single-use. React StrictMode runs effects twice in development: without this guard the
    // second call would turn a successful verification into an "already used" error.
    if (tried.current === token) return;
    tried.current = token;
    api.post("/auth/verify-email", { token }).then(() => { setState("ok"); if (user) refreshUser(); })
      .catch((e) => { const fe = toFriendlyError(e); setState("fail"); setMsg(fe.message); setCode(fe.code); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  const sendNew = async () => {
    setSending(true);
    try { const { data } = await api.post<ResendResult>("/auth/resend-verification"); toast(data.delivery === "sent" ? "success" : "info", data.detail); }
    catch (e) { toast("error", toFriendlyError(e).message); }
    finally { setSending(false); }
  };
  return (
    <Shell title="Email verification">
      {state === "loading" && <p role="status" className="text-sm text-slate-600">Verifying...</p>}
      {state === "ok" && <p role="status" className="flex items-center gap-2 text-sm text-mint-700"><CheckCircle2 className="h-5 w-5" />Your email address is verified.</p>}
      {state === "fail" && <p role="alert" className="flex items-center gap-2 text-sm text-danger-700"><XCircle className="h-5 w-5 shrink-0" />{msg}</p>}
      {state === "fail" && user && !user.email_verified && (code === "token_expired" || code === "token_invalid") &&
        <Button variant="secondary" className="mt-4 w-full" loading={sending} onClick={sendNew}>Send me a new verification link</Button>}
      {state === "fail" && !user && (code === "token_expired" || code === "token_invalid") &&
        <p className="mt-3 text-sm text-slate-600">Sign in, then use <strong>Resend verification email</strong> on your dashboard to get a fresh link.</p>}
      <Link className="btn btn-primary mt-6 w-full" to={user ? "/dashboard" : "/login"}>Continue</Link>
    </Shell>
  );
}
export { EmergencyAlert };
