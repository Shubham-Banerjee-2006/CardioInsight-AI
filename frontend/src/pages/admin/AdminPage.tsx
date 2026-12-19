import { useState } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, PageHeader, PageSkeleton, Pagination, Select, Stat, TextInput } from "@/components/ui";
import { DailyBar, SimpleLine } from "@/components/charts";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, toFriendlyError } from "@/lib/api";
import { fmtDateTime, fmtNum } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import clsx from "clsx";

const TABS = ["Overview", "Users", "Model performance", "Monitoring", "Audit logs", "System"] as const;
type Tab = (typeof TABS)[number];
type Obj = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("Overview");
  return (
    <>
      <PageHeader title="Administration" subtitle="Aggregate operational data. Individual health records are not available here." />
      <div role="tablist" aria-label="Admin sections" className="mb-6 flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={clsx("whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium", tab === t ? "border-teal-600 text-navy-900" : "border-transparent text-slate-500 hover:text-navy-900")}>{t}</button>)}
      </div>
      <div role="tabpanel">{tab === "Overview" && <Overview />}{tab === "Users" && <Users />}{tab === "Model performance" && <Performance />}{tab === "Monitoring" && <Monitoring />}{tab === "Audit logs" && <Audit />}{tab === "System" && <System />}</div>
    </>
  );
}

function Wrap<T>({ r, children }: { r: ReturnType<typeof useFetch<T>>; children: (d: T) => React.ReactNode }) {
  if (r.loading) return <PageSkeleton />;
  if (r.error || !r.data) return <ErrorState message={r.error ?? "No data"} onRetry={r.reload} />;
  return <>{children(r.data)}</>;
}

function Overview() {
  const r = useFetch<Obj>("/admin/dashboard");
  return <Wrap r={r}>{(d) => (<>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"><Stat label="Registered users" value={d.total_users} note={`${d.active_users} active · ${d.new_users_30d} new (30 d)`} /><Stat label="Predictions made" value={d.total_predictions} /><Stat label="Saved assessments" value={d.saved_assessments} /><Stat label="Active model" value={<span className="text-lg">{d.model.name ?? "-"}</span>} note={d.model.version ? `v${d.model.version}` : "Unavailable"} /></div>
    <div className="mt-6 grid gap-6 lg:grid-cols-2"><Card className="p-6"><h2 className="font-semibold">Daily predictions (30 days)</h2>{d.daily_assessments.length ? <DailyBar data={d.daily_assessments} label="Predictions" /> : <EmptyState title="No predictions yet" text="Counts appear after the first assessment." />}</Card>
      <Card className="p-6"><h2 className="font-semibold">Daily sign-ups (30 days)</h2>{d.daily_signups.length ? <DailyBar data={d.daily_signups} label="Sign-ups" /> : <EmptyState title="No sign-ups yet" text="Counts appear after the first registration." />}</Card></div></>)}</Wrap>;
}

function Users() {
  const { user: me } = useAuth(); const { toast } = useToast();
  const [q, setQ] = useState(""); const [applied, setApplied] = useState(""); const [page, setPage] = useState(1);
  const r = useFetch<Obj>("/admin/users", { q: applied || undefined, page, page_size: 15 });
  const patch = async (id: string, body: Obj) => { try { await api.patch(`/admin/users/${id}`, body); toast("success", "User updated."); r.reload(); } catch (e) { toast("error", toFriendlyError(e).message); } };
  return (<>
    <Card className="mb-4 p-4"><form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setApplied(q); setPage(1); }}><div className="w-72 max-w-full"><Field label="Search users" htmlFor="uq"><TextInput id="uq" placeholder="Name or email" value={q} onChange={(e) => setQ(e.target.value)} /></Field></div><Button type="submit">Search</Button></form></Card>
    <Wrap r={r}>{(d) => <Card>{d.items.length === 0 ? <EmptyState title="No users found" text="Try a different search." /> : <>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="sr-only">Registered users</caption><thead className="border-b text-xs uppercase tracking-wide text-slate-500"><tr>{["User", "Role", "Status", "Assessments", "Last sign-in", "Actions"].map((h) => <th key={h} className="px-4 py-3" scope="col">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{d.items.map((u: Obj) => (<tr key={u.id}><td className="px-4 py-3"><p className="font-medium">{u.full_name}</p><p className="text-xs text-slate-500">{u.email}</p></td>
          <td className="px-4 py-3"><Badge tone={u.role === "ADMIN" ? "navy" : "gray"}>{u.role}</Badge></td><td className="px-4 py-3"><Badge tone={u.is_active ? "green" : "red"}>{u.is_active ? "Active" : "Disabled"}</Badge></td>
          <td className="px-4 py-3">{u.assessment_count}</td><td className="whitespace-nowrap px-4 py-3 text-slate-500">{u.last_login_at ? fmtDateTime(u.last_login_at) : "Never"}</td>
          <td className="whitespace-nowrap px-4 py-3">{u.id === me?.id ? <span className="text-xs text-slate-400">You</span> : <div className="flex gap-1"><Button variant="secondary" className="px-3 py-1.5" onClick={() => patch(u.id, { is_active: !u.is_active })}>{u.is_active ? "Disable" : "Enable"}</Button><Button variant="ghost" className="px-3 py-1.5" onClick={() => patch(u.id, { role: u.role === "ADMIN" ? "USER" : "ADMIN" })}>{u.role === "ADMIN" ? "Make user" : "Make admin"}</Button></div>}</td></tr>))}</tbody></table></div>
      <Pagination page={d.page} pageSize={d.page_size} total={d.total} onChange={setPage} /></>}</Card>}</Wrap></>);
}

function Performance() {
  const r = useFetch<Obj>("/admin/model-performance");
  return <Wrap r={r}>{(d) => { const m = d.metrics, t = m.test, cm = t.confusion_matrix; return (<>
    <div className="mb-4 rounded-lg bg-warn-50 p-3 text-xs text-warn-700">{m.caveat}</div>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"><Stat label="ROC-AUC" value={fmtNum(t.roc_auc, 4)} note={`95% CI ${fmtNum(m.test_roc_auc_95ci[0], 4)} to ${fmtNum(m.test_roc_auc_95ci[1], 4)}`} /><Stat label="PR-AUC" value={fmtNum(t.pr_auc, 4)} /><Stat label="Brier score" value={fmtNum(t.brier, 4)} note="Lower is better" /><Stat label="Log loss" value={fmtNum(t.log_loss, 4)} /></div>
    <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4"><Stat label="Accuracy" value={fmtNum(t.accuracy)} /><Stat label="Precision" value={fmtNum(t.precision)} /><Stat label="Recall" value={fmtNum(t.recall)} /><Stat label="Specificity" value={fmtNum(t.specificity)} note={`F1 ${fmtNum(t.f1)} · threshold ${t.threshold}`} /></div>
    <div className="mt-6 grid gap-6 lg:grid-cols-3">
      <Card className="p-6"><h2 className="font-semibold">Confusion matrix (test set)</h2><table className="mt-4 w-full text-center text-sm"><thead><tr><th /><th className="p-2 text-xs text-slate-500">Predicted 0</th><th className="p-2 text-xs text-slate-500">Predicted 1</th></tr></thead><tbody><tr><th className="p-2 text-left text-xs text-slate-500">Actual 0</th><td className="rounded bg-mint-50 p-4 text-lg font-bold">{cm.tn}</td><td className="rounded bg-warn-50 p-4 text-lg font-bold">{cm.fp}</td></tr><tr><th className="p-2 text-left text-xs text-slate-500">Actual 1</th><td className="rounded bg-warn-50 p-4 text-lg font-bold">{cm.fn}</td><td className="rounded bg-mint-50 p-4 text-lg font-bold">{cm.tp}</td></tr></tbody></table></Card>
      <Card className="p-6"><h2 className="font-semibold">ROC curve</h2><SimpleLine data={m.curves.roc} xKey="x" yKey="y" xLabel="False positive rate" yLabel="True positive rate" diagonal /></Card>
      <Card className="p-6"><h2 className="font-semibold">Calibration curve</h2><SimpleLine data={m.curves.calibration} xKey="predicted" yKey="observed" xLabel="Mean predicted probability" yLabel="Observed fraction" diagonal /></Card></div>
    <Card className="mt-6 p-6"><h2 className="font-semibold">Model selection ({m.decision === "baseline_retained" ? "existing model retained" : "challenger adopted"})</h2><p className="mt-1 text-sm text-slate-600">{m.selection_rule}</p>
      <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><caption className="sr-only">Candidate models</caption><thead className="border-b text-xs uppercase tracking-wide text-slate-500"><tr>{["Model", "CV ROC-AUC", "± SD", "Paired Δ vs existing", "SE"].map((h) => <th key={h} className="px-3 py-2" scope="col">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">{m.candidates.map((c: Obj) => <tr key={c.model}><td className="px-3 py-2 font-medium">{c.model}</td><td className="px-3 py-2">{fmtNum(c.cv_roc_auc_mean, 4)}</td><td className="px-3 py-2">{fmtNum(c.cv_roc_auc_std, 4)}</td><td className="px-3 py-2">{c.paired_diff_vs_baseline >= 0 ? "+" : ""}{fmtNum(c.paired_diff_vs_baseline, 4)}</td><td className="px-3 py-2">{fmtNum(c.paired_diff_se, 4)}</td></tr>)}</tbody></table></div></Card>
    <Card className="mt-6 p-6"><h2 className="font-semibold">Versions</h2><ul className="mt-3 divide-y divide-slate-100 text-sm">{d.registry.versions.map((v: Obj) => <li key={v.version} className="flex flex-wrap items-center justify-between gap-2 py-2"><span><strong>v{v.version}</strong> · {v.model_name} · {v.decision.replace("_", " ")}</span>{v.version === d.registry.active_version && <Badge tone="green">Active</Badge>}</li>)}</ul></Card></>); }}</Wrap>;
}

function Monitoring() {
  const r = useFetch<Obj>("/admin/model-monitoring", { days: 30 });
  return <Wrap r={r}>{(d) => (<>
    <Card className="p-6"><h2 className="font-semibold">Input drift (PSI, last {d.drift.window_days ?? 30} days)</h2>
      {d.drift.status === "insufficient_data" ? <p className="mt-2 text-sm text-slate-600">Not enough saved assessments yet ({d.drift.samples} of {d.drift.min_samples} needed). Drift is computed in aggregate from consenting users' saved assessments only.</p> : <>
        <p className="mt-2 text-sm">Status: <Badge tone={d.drift.status === "stable" ? "green" : d.drift.status === "watch" ? "amber" : "red"}>{d.drift.status}</Badge> · max PSI {d.drift.max_psi}</p>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">Feature</th><th className="px-3 py-2">PSI</th></tr></thead><tbody className="divide-y divide-slate-100">{d.drift.features.map((f: Obj) => <tr key={f.feature}><td className="px-3 py-2">{f.feature}</td><td className="px-3 py-2">{f.psi}</td></tr>)}</tbody></table></div></>}
      <p className="mt-3 text-xs text-slate-500">{d.drift.note}</p></Card>
    <Card className="mt-6 p-6"><h2 className="font-semibold">Prediction stream</h2>{d.prediction_stream.length === 0 ? <EmptyState title="No predictions yet" text="Mean probability and positive rate appear here as predictions are made." /> : <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">Date</th><th className="px-3 py-2">Predictions</th><th className="px-3 py-2">Mean probability</th><th className="px-3 py-2">Positive rate</th></tr></thead><tbody className="divide-y divide-slate-100">{d.prediction_stream.map((s: Obj) => <tr key={s.date}><td className="px-3 py-2">{s.date}</td><td className="px-3 py-2">{s.count}</td><td className="px-3 py-2">{fmtNum(s.mean_probability)}</td><td className="px-3 py-2">{fmtNum(s.positive_rate)}</td></tr>)}</tbody></table></div>}</Card></>)}</Wrap>;
}

function Audit() {
  const [page, setPage] = useState(1); const [action, setAction] = useState("");
  const r = useFetch<Obj>("/admin/audit-logs", { page, page_size: 20, action: action || undefined });
  const actions = ["login", "login_failed", "register", "logout", "assessment_saved", "assessment_deleted", "password_changed", "account_deleted", "admin_user_deactivated", "admin_role_changed"];
  return (<><Card className="mb-4 p-4"><div className="w-64"><Field label="Filter by action" htmlFor="act"><Select id="act" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}><option value="">All actions</option>{actions.map((a) => <option key={a}>{a}</option>)}</Select></Field></div></Card>
    <Wrap r={r}>{(d) => <Card>{d.items.length === 0 ? <EmptyState title="No entries" text="No audit entries match this filter." /> : <><div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="sr-only">Audit log</caption><thead className="border-b text-xs uppercase tracking-wide text-slate-500"><tr>{["Time", "Action", "Actor", "Resource", "Outcome"].map((h) => <th key={h} className="px-4 py-3" scope="col">{h}</th>)}</tr></thead>
      <tbody className="divide-y divide-slate-100">{d.items.map((l: Obj) => <tr key={l.id}><td className="whitespace-nowrap px-4 py-2.5 text-slate-500">{fmtDateTime(l.created_at)}</td><td className="px-4 py-2.5 font-medium">{l.action}</td><td className="px-4 py-2.5 font-mono text-xs text-slate-500">{l.user_id ? l.user_id.slice(0, 8) : "-"} {l.actor_role && <Badge tone="gray">{l.actor_role}</Badge>}</td><td className="px-4 py-2.5 text-xs text-slate-500">{l.resource ? `${l.resource} ${l.resource_id?.slice(0, 8) ?? ""}` : "-"}</td><td className="px-4 py-2.5"><Badge tone={l.success ? "green" : "red"}>{l.success ? "OK" : "Failed"}</Badge></td></tr>)}</tbody></table></div>
      <Pagination page={d.page} pageSize={d.page_size} total={d.total} onChange={setPage} /></>}</Card>}</Wrap></>);
}

function System() {
  const h = useFetch<Obj>("/admin/system-health"); const c = useFetch<Obj>("/admin/system-config"); const ds = useFetch<Obj>("/admin/dataset-info");
  return (<div className="space-y-6">
    <Wrap r={h}>{(d) => <Card className="p-6"><div className="flex items-center justify-between"><h2 className="font-semibold">System health and API status</h2><Badge tone={d.status === "ok" ? "green" : "amber"}>{d.status}</Badge></div>
      <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4"><div><dt className="text-slate-500">API version</dt><dd className="font-medium">{d.api_version}</dd></div><div><dt className="text-slate-500">Uptime</dt><dd className="font-medium">{Math.floor(d.uptime_seconds / 60)} min</dd></div>
        <div><dt className="text-slate-500">Database</dt><dd className="font-medium">{d.components.database.ok ? `OK (${d.components.database.dialect}, ${d.components.database.latency_ms} ms)` : "Unavailable"}</dd></div><div><dt className="text-slate-500">Model</dt><dd className="font-medium">{d.components.model.ok ? `Loaded v${d.components.model.version}` : "Unavailable"}</dd></div>
        <div><dt className="text-slate-500">Email delivery</dt><dd className="font-medium">{d.components.email.configured ? `Configured (${d.components.email.provider})` : d.components.email.provider === "console" ? "Dev console only (nothing is sent)" : "Not configured"}</dd></div><div><dt className="text-slate-500">Google sign-in</dt><dd className="font-medium">{d.components.google_oauth.configured ? "Configured" : "Not configured"}</dd></div><div><dt className="text-slate-500">Environment</dt><dd className="font-medium">{d.environment}</dd></div><div><dt className="text-slate-500">Runtime</dt><dd className="font-medium">Python {d.runtime.python}</dd></div></dl></Card>}</Wrap>
    <Wrap r={c}>{(d) => <Card className="p-6"><h2 className="font-semibold">Configuration (non-secret)</h2><dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">{Object.entries(d).map(([k, v]) => <div key={k}><dt className="text-slate-500">{k.replace(/_/g, " ")}</dt><dd className="break-words font-medium">{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>)}</dl></Card>}</Wrap>
    <Wrap r={ds}>{(d) => <Card className="p-6"><h2 className="font-semibold">Dataset information</h2><p className="mt-2 rounded-lg bg-warn-50 p-3 text-xs text-warn-700">{d.note}</p>{d.audit && <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-4"><div><dt className="text-slate-500">Rows</dt><dd className="font-medium">{d.audit.rows.toLocaleString()}</dd></div><div><dt className="text-slate-500">Missing values</dt><dd className="font-medium">{d.audit.missing_values}</dd></div><div><dt className="text-slate-500">Duplicate rows</dt><dd className="font-medium">{d.audit.duplicate_rows}</dd></div><div><dt className="text-slate-500">Positive rate</dt><dd className="font-medium">{(d.audit.class_balance.positive_rate * 100).toFixed(1)}%</dd></div></dl>}</Card>}</Wrap></div>);
}
