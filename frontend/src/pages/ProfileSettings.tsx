import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Badge, Button, Card, Field, Modal, PageHeader, TextInput } from "@/components/ui";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, toFriendlyError } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { nameRule, passwordRules } from "@/lib/schema";
import type { User } from "@/lib/types";

export function ProfilePage() {
  const { user, setUser } = useAuth(); const { toast } = useToast();
  const { register, handleSubmit, formState: { errors, isSubmitting, isDirty } } = useForm<{ full_name: string }>({ resolver: zodResolver(z.object({ full_name: nameRule })), defaultValues: { full_name: user?.full_name } });
  const save = handleSubmit(async (v) => { try { const r = await api.put<User>("/users/profile", v); setUser(r.data); toast("success", "Profile updated."); } catch (e) { toast("error", toFriendlyError(e).message); } });
  if (!user) return null;
  return (
    <div className="max-w-2xl"><PageHeader title="Profile" subtitle="Your personal details." />
      <Card className="p-6">
        <form onSubmit={save} className="space-y-4" noValidate>
          <Field label="Full name" htmlFor="full_name" error={errors.full_name?.message}><TextInput id="full_name" autoComplete="name" invalid={!!errors.full_name} {...register("full_name")} /></Field>
          <Field label="Email" htmlFor="email" hint="Your email address cannot be changed here."><TextInput id="email" value={user.email} disabled readOnly /></Field>
          <Button type="submit" loading={isSubmitting} disabled={!isDirty}>Save changes</Button>
        </form>
        <dl className="mt-6 grid gap-3 border-t border-slate-100 pt-5 text-sm sm:grid-cols-2">
          <div><dt className="text-slate-500">Email status</dt><dd className="mt-1"><Badge tone={user.email_verified ? "green" : "amber"}>{user.email_verified ? "Verified" : "Not verified"}</Badge></dd></div>
          <div><dt className="text-slate-500">Role</dt><dd className="mt-1"><Badge tone="navy">{user.role}</Badge></dd></div>
          <div><dt className="text-slate-500">Member since</dt><dd className="font-medium">{fmtDateTime(user.created_at)}</dd></div>
          <div><dt className="text-slate-500">Sign-in methods</dt><dd className="font-medium">{[user.has_password && "Password", user.google_linked && "Google"].filter(Boolean).join(", ")}</dd></div>
        </dl>
      </Card>
    </div>
  );
}

const pwSchema = z.object({ current_password: z.string().min(1, "Enter your current password"), new_password: passwordRules, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match" });

export function SettingsPage() {
  const { user, setUser, logout } = useAuth(); const { toast } = useToast(); const nav = useNavigate();
  const [del, setDel] = useState(false); const [delPw, setDelPw] = useState(""); const [delTxt, setDelTxt] = useState(""); const [busy, setBusy] = useState(false); const [clear, setClear] = useState(false);
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<z.infer<typeof pwSchema>>({ resolver: zodResolver(pwSchema) });
  if (!user) return null;
  const changePw = handleSubmit(async (v) => { try { const r = await api.post<User>("/auth/change-password", { current_password: v.current_password, new_password: v.new_password }); setUser(r.data); reset(); toast("success", "Password changed. Other devices were signed out."); } catch (e) { toast("error", toFriendlyError(e).message); } });
  const consent = async (on: boolean) => { try { const r = await api.put<User>("/users/consent", { store_assessments: on }); setUser(r.data); toast("success", on ? "Consent recorded." : "Consent withdrawn. Future assessments will not be stored unless you opt in again."); } catch (e) { toast("error", toFriendlyError(e).message); } };
  const exportData = async () => { try { const r = await api.get("/users/data-export"); const url = URL.createObjectURL(new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" })); const a = document.createElement("a"); a.href = url; a.download = "my-cardioinsight-data.json"; a.click(); URL.revokeObjectURL(url); } catch (e) { toast("error", toFriendlyError(e).message); } };
  const clearHistory = async () => { setBusy(true); try { await api.delete("/predictions"); toast("success", "All saved assessments deleted."); setClear(false); } catch (e) { toast("error", toFriendlyError(e).message); } finally { setBusy(false); } };
  const delAccount = async () => { setBusy(true); try { await api.delete("/users/account", { data: { password: user.has_password ? delPw : null, confirm: "DELETE" } }); toast("success", "Your account and data were permanently deleted."); nav("/", { replace: true }); await logout().catch(() => undefined); } catch (e) { toast("error", toFriendlyError(e).message); setBusy(false); } };
  return (
    <div className="max-w-2xl space-y-6"><PageHeader title="Settings" subtitle="Security and privacy controls." />
      <Card className="p-6"><h2 className="font-semibold">Change password</h2>
        {user.has_password ? <form onSubmit={changePw} className="mt-4 space-y-4" noValidate>
          <Field label="Current password" htmlFor="current_password" error={errors.current_password?.message}><TextInput id="current_password" type="password" autoComplete="current-password" invalid={!!errors.current_password} {...register("current_password")} /></Field>
          <Field label="New password" htmlFor="new_password" error={errors.new_password?.message} hint="At least 10 characters, with letters and numbers."><TextInput id="new_password" type="password" autoComplete="new-password" invalid={!!errors.new_password} {...register("new_password")} /></Field>
          <Field label="Confirm new password" htmlFor="confirm" error={errors.confirm?.message}><TextInput id="confirm" type="password" autoComplete="new-password" invalid={!!errors.confirm} {...register("confirm")} /></Field>
          <Button type="submit" loading={isSubmitting}>Update password</Button></form> : <p className="mt-2 text-sm text-slate-600">Your account signs in with Google, so there is no password to change.</p>}
      </Card>
      <Card className="p-6"><h2 className="font-semibold">Privacy and data</h2>
        <div className="mt-4 flex items-start justify-between gap-4 text-sm"><div><p className="font-medium">Consent to store assessments</p><p className="text-slate-600">{user.store_assessments_consent ? "You have consented. Saving is still optional each time." : "Not given. You will be asked when you choose to save an assessment."}</p></div>
          {user.store_assessments_consent && <Button variant="secondary" onClick={() => consent(false)}>Withdraw</Button>}</div>
        <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-100 pt-5"><Button variant="secondary" onClick={exportData}>Download my data (JSON)</Button><Button variant="secondary" onClick={() => setClear(true)}>Delete all my assessments</Button></div>
      </Card>
      <Card className="border-danger-500/30 p-6"><h2 className="font-semibold text-danger-700">Delete account</h2><p className="mt-1 text-sm text-slate-600">Permanently deletes your profile, sessions and every saved assessment. This cannot be undone.</p><Button variant="danger" className="mt-4" onClick={() => setDel(true)}>Delete my account</Button></Card>
      <Modal open={clear} title="Delete all assessments?" onClose={() => setClear(false)}><p className="text-sm text-slate-600">Every saved assessment will be permanently removed.</p><div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={() => setClear(false)}>Cancel</Button><Button variant="danger" loading={busy} onClick={clearHistory}>Delete all</Button></div></Modal>
      <Modal open={del} title="Delete your account?" onClose={() => setDel(false)}>
        <div className="space-y-3 text-sm"><p className="text-slate-600">This permanently deletes your account and all data.</p>
          {user.has_password && <Field label="Password" htmlFor="del_pw"><TextInput id="del_pw" type="password" value={delPw} onChange={(e) => setDelPw(e.target.value)} autoComplete="current-password" /></Field>}
          <Field label='Type "DELETE" to confirm' htmlFor="del_txt"><TextInput id="del_txt" value={delTxt} onChange={(e) => setDelTxt(e.target.value)} /></Field></div>
        <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={() => setDel(false)}>Cancel</Button><Button variant="danger" loading={busy} disabled={delTxt !== "DELETE" || (user.has_password && !delPw)} onClick={delAccount}>Delete account</Button></div>
      </Modal>
    </div>
  );
}
