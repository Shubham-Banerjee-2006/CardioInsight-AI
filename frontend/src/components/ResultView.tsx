import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { Badge, Card, Disclaimer, EmergencyAlert } from "@/components/ui";
import { ContributionChart, ProbabilityGauge } from "@/components/charts";
import { fmtDateTime, formatFeatureValue } from "@/lib/format";
import type { FormSchema, Prediction } from "@/lib/types";

export default function ResultView({ result, schema }: { result: Prediction; schema: FormSchema | null }) {
  const contribs = result.explanation.contributions;
  const up = contribs.filter((c) => c.direction === "increases").slice(0, 4);
  const down = contribs.filter((c) => c.direction === "decreases").slice(0, 4);
  const positive = result.prediction === 1;
  return (
    <div className="space-y-6">
      <EmergencyAlert text={result.emergency_notice} />
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="p-6 lg:col-span-2">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Model estimate</h2>
          <ProbabilityGauge probability={result.probability} threshold={result.threshold} display={result.probability_display} />
          <div className="mt-2 flex flex-wrap items-center justify-center gap-2"><Badge tone={positive ? "amber" : "teal"}>{result.prediction_label}</Badge><Badge tone="gray">threshold {(result.threshold * 100).toFixed(0)}%</Badge></div>
          <p className="mt-4 text-sm text-slate-600">{positive ? "The model's estimate is at or above its decision threshold for the heart-disease class in its training data." : "The model's estimate is below its decision threshold for the heart-disease class in its training data."} This is a statistical output, not a diagnosis.</p>
          <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 text-sm">
            <div><dt className="text-slate-500">Date</dt><dd className="font-medium">{fmtDateTime(result.created_at)}</dd></div>
            <div><dt className="text-slate-500">Model</dt><dd className="font-medium">{result.model_name} v{result.model_version}</dd></div>
            <div className="col-span-2"><dt className="text-slate-500">Stored</dt><dd className="font-medium">{result.saved ? "Saved to your private history" : "Not stored. This result disappears when you leave the page."}</dd></div>
          </dl>
        </Card>
        <Card className="p-6 lg:col-span-3">
          <h2 className="text-lg font-semibold">What shaped this estimate</h2>
          <p className="mt-1 text-sm text-slate-600">Amber bars pushed the model's score up, teal bars pushed it down. These describe the model's calculation only, not medical causes.</p>
          <div className="mt-4"><ContributionChart items={contribs} /></div>
        </Card>
      </div>
      <div className="grid gap-6 md:grid-cols-2">
        <Card className="p-6"><h3 className="font-semibold">Raised the model's estimate</h3>
          <ul className="mt-3 space-y-2 text-sm text-slate-700">{up.length ? up.map((c) => <li key={c.feature}>{c.sentence}</li>) : <li className="text-slate-500">No input raised it noticeably.</li>}</ul></Card>
        <Card className="p-6"><h3 className="font-semibold">Lowered the model's estimate</h3>
          <ul className="mt-3 space-y-2 text-sm text-slate-700">{down.length ? down.map((c) => <li key={c.feature}>{c.sentence}</li>) : <li className="text-slate-500">No input lowered it noticeably.</li>}</ul></Card>
      </div>
      <Card className="p-6">
        <h3 className="font-semibold">Submitted information</h3>
        <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {schema && Object.entries(schema.features).map(([k, m]) => <div key={k}><dt className="text-slate-500">{m.label}</dt><dd className="font-medium text-navy-900">{formatFeatureValue(m, result.inputs[k])}</dd></div>)}
        </dl>
      </Card>
      <Card className="flex gap-3 bg-navy-50/60 p-5 text-sm text-slate-700">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-teal-700" aria-hidden />
        <div className="space-y-2"><p><strong>How to read this.</strong> The percentage is how strongly the model's learned pattern matches the heart-disease class in its training data. It does not say how likely you are to have or develop heart disease, and changing one input does not promise any particular change in the result.</p>
          <p>The model was trained on a dataset that appears synthetic and has had no clinical validation. Please discuss any health concern with a doctor. <Link to="/disclaimer" className="font-medium text-teal-700 underline">Medical disclaimer</Link></p><Disclaimer /></div>
      </Card>
    </div>
  );
}
