import { useState } from "react";
import { Card, ErrorState, PageHeader, PageSkeleton, Select, Stat } from "@/components/ui";
import { DependencePlot, ImportanceChart, SummaryPlot } from "@/components/charts";
import { fmtNum } from "@/lib/format";
import { useFetch } from "@/lib/hooks";

interface Explain { units: string; importance: { feature: string; label: string; mean_abs_shap: number }[]; samples: Record<string, { values: number[]; shap: number[] }>; features: Record<string, { label: string }>; note: string }
interface Metrics { version: string; model: string; test: Record<string, number>; test_roc_auc_95ci: number[]; caveat: string; evaluation: string }

export default function InsightsPage() {
  const ex = useFetch<Explain>("/model/explainability"); const mt = useFetch<Metrics>("/model/metrics");
  const [feat, setFeat] = useState("age");
  if (ex.loading || mt.loading) return <PageSkeleton />;
  if (ex.error || !ex.data) return <ErrorState message={ex.error ?? "Unavailable"} onRetry={ex.reload} />;
  const d = ex.data; const labels = Object.fromEntries(Object.entries(d.features).map(([k, v]) => [k, v.label]));
  const sample = d.samples[feat];
  return (
    <>
      <PageHeader title="Model insights" subtitle="How the model uses each input overall, computed on its own held-out test data. These are descriptions of the model, not of medical causes." />
      {mt.data && <><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"><Stat label="Model" value={<span className="text-lg">{mt.data.model}</span>} note={`Version ${mt.data.version}`} /><Stat label="ROC-AUC" value={fmtNum(mt.data.test.roc_auc)} note={`95% CI ${fmtNum(mt.data.test_roc_auc_95ci[0])} to ${fmtNum(mt.data.test_roc_auc_95ci[1])}`} /><Stat label="Recall" value={fmtNum(mt.data.test.recall)} /><Stat label="Precision" value={fmtNum(mt.data.test.precision)} /></div>
        <p className="mt-3 rounded-lg bg-warn-50 p-3 text-xs text-warn-700">{mt.data.evaluation} {mt.data.caveat}</p></>}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="p-6"><h2 className="font-semibold">Global feature importance</h2><p className="mb-2 mt-1 text-xs text-slate-500">Mean absolute SHAP value ({d.units}).</p><ImportanceChart data={d.importance} /></Card>
        <Card className="p-6"><h2 className="font-semibold">SHAP summary</h2><p className="mb-2 mt-1 text-xs text-slate-500">Each dot is one person from the model's test data. Position shows the effect on the model's score; colour shows the input value.</p><SummaryPlot samples={d.samples} order={d.importance.map((i) => i.feature)} labels={labels} /></Card>
        <Card className="p-6 lg:col-span-2"><div className="flex flex-wrap items-end justify-between gap-3"><div><h2 className="font-semibold">Feature dependence</h2><p className="mt-1 text-xs text-slate-500">How the model's contribution changes with one input's value.</p></div>
          <div className="w-64"><label htmlFor="dep" className="label">Input</label><Select id="dep" value={feat} onChange={(e) => setFeat(e.target.value)}>{d.importance.filter((i) => d.samples[i.feature]).map((i) => <option key={i.feature} value={i.feature}>{i.label}</option>)}</Select></div></div>
          {sample && <div className="mt-4"><DependencePlot values={sample.values} shap={sample.shap} xLabel={labels[feat]} /></div>}</Card>
      </div>
      <p className="mt-4 text-xs text-slate-500">{d.note}</p>
    </>
  );
}
