import { useState } from "react";
import { Link } from "react-router-dom";
import { Download, FileSpreadsheet, Search } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, PageHeader, Pagination, Select, Skeleton, TextInput } from "@/components/ui";
import { useToast } from "@/context/ToastContext";
import { downloadFile, toFriendlyError } from "@/lib/api";
import { fmtDateTime, pct } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { AssessmentSummary, Page } from "@/lib/types";

export default function HistoryPage() {
  const { toast } = useToast();
  const [f, setF] = useState({ q: "", date_from: "", date_to: "", prediction: "", sort: "created_at", order: "desc" });
  const [applied, setApplied] = useState(f); const [page, setPage] = useState(1);
  const params = Object.fromEntries(Object.entries({ ...applied, page, page_size: 10 }).filter(([, v]) => v !== ""));
  const { data, loading, error, reload } = useFetch<Page<AssessmentSummary>>("/predictions", params);
  const set = (k: string, v: string) => setF((s) => ({ ...s, [k]: v }));
  const exp = async (url: string, name: string) => { try { await downloadFile(url, name); } catch (e) { toast("error", toFriendlyError(e).message); } };
  const range = { ...(applied.date_from && { date_from: applied.date_from }), ...(applied.date_to && { date_to: applied.date_to }) };
  const qs = new URLSearchParams(range as Record<string, string>).toString();
  return (
    <>
      <PageHeader title="Assessment history" subtitle="Only you can see these records." actions={<Button variant="secondary" onClick={() => exp(`/reports/export/excel${qs ? "?" + qs : ""}`, "history.xlsx")}><FileSpreadsheet className="h-4 w-4" />Export to Excel</Button>} />
      <Card className="mb-5 p-4">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6" onSubmit={(e) => { e.preventDefault(); setApplied(f); setPage(1); }} role="search">
          <div className="lg:col-span-2"><Field label="Search" htmlFor="q"><div className="relative"><Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" aria-hidden /><TextInput id="q" className="pl-9" placeholder="ID, result or model version" value={f.q} onChange={(e) => set("q", e.target.value)} /></div></Field></div>
          <Field label="From" htmlFor="date_from"><TextInput id="date_from" type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></Field>
          <Field label="To" htmlFor="date_to"><TextInput id="date_to" type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></Field>
          <Field label="Result" htmlFor="prediction"><Select id="prediction" value={f.prediction} onChange={(e) => set("prediction", e.target.value)}><option value="">All</option><option value="1">Positive model output</option><option value="0">Negative model output</option></Select></Field>
          <Field label="Sort" htmlFor="sort"><Select id="sort" value={`${f.sort}:${f.order}`} onChange={(e) => { const [s, o] = e.target.value.split(":"); setF((x) => ({ ...x, sort: s, order: o })); }}><option value="created_at:desc">Newest first</option><option value="created_at:asc">Oldest first</option><option value="probability:desc">Highest probability</option><option value="probability:asc">Lowest probability</option></Select></Field>
          <div className="flex gap-2 sm:col-span-2 lg:col-span-6"><Button type="submit">Apply filters</Button><Button type="button" variant="ghost" onClick={() => { const r = { q: "", date_from: "", date_to: "", prediction: "", sort: "created_at", order: "desc" }; setF(r); setApplied(r); setPage(1); }}>Reset</Button></div>
        </form>
      </Card>
      {error ? <ErrorState message={error} onRetry={reload} /> : (
        <Card>
          {loading ? <div className="space-y-3 p-5">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-12" />)}</div> :
            !data || data.total === 0 ? <EmptyState title="No assessments found" text={Object.values(applied).some((v) => v && v !== "created_at" && v !== "desc") ? "No assessments match these filters." : "You have no saved assessments yet. Saved assessments appear here."} action={<Link className="btn btn-primary" to="/assessment">Start an assessment</Link>} /> : (
              <>
                <div className="overflow-x-auto"><table className="w-full text-left text-sm">
                  <caption className="sr-only">Your saved assessments</caption>
                  <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3" scope="col">Date</th><th className="px-4 py-3" scope="col">Model probability</th><th className="px-4 py-3" scope="col">Model output</th><th className="px-4 py-3" scope="col">Model</th><th className="px-4 py-3 text-right" scope="col">Actions</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">{data.items.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-50"><td className="whitespace-nowrap px-4 py-3">{fmtDateTime(a.created_at)}</td><td className="px-4 py-3 font-semibold">{pct(a.probability)}</td>
                      <td className="px-4 py-3"><Badge tone={a.prediction ? "amber" : "teal"}>{a.prediction_label}</Badge></td><td className="px-4 py-3 text-slate-500">v{a.model_version}</td>
                      <td className="whitespace-nowrap px-4 py-3 text-right"><Link className="btn btn-ghost px-3" to={`/assessments/${a.id}`}>View</Link><button className="btn btn-ghost px-3" aria-label={`Download PDF for ${fmtDateTime(a.created_at)}`} onClick={() => exp(`/reports/${a.id}/pdf`, "report.pdf")}><Download className="h-4 w-4" /></button></td></tr>))}</tbody>
                </table></div>
                <Pagination page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>)}
        </Card>)}
    </>
  );
}
