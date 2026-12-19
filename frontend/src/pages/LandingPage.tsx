import { Link } from "react-router-dom";
import { Activity, BarChart3, FileText, Lock, ShieldCheck, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { EmergencyAlert } from "@/components/ui";

interface Info { version: string; model_name: string; training_rows: number }

const FEATURES = [
  { icon: Activity, title: "Guided assessment", text: "A four-step form with units, help text and strict validation for the 20 inputs the model uses." },
  { icon: Sparkles, title: "Explainable output", text: "SHAP shows which inputs moved the model's estimate for you, in plain language, with no causal claims." },
  { icon: Lock, title: "Private by design", text: "Every account is isolated. Assessments are stored only if you explicitly consent, and you can delete them at any time." },
  { icon: FileText, title: "Reports", text: "Download a PDF report for any saved assessment or your whole history as a formatted Excel workbook." },
  { icon: BarChart3, title: "Honest evaluation", text: "Calibration, PR-AUC, Brier score and confidence intervals, reported with their limits." },
  { icon: ShieldCheck, title: "Security first", text: "Argon2 password hashing, short-lived tokens, CSRF protection, rate limiting and audit logging." },
];

export default function LandingPage() {
  const [info, setInfo] = useState<Info | null>(null);
  useEffect(() => { api.get<Info>("/model/info").then((r) => setInfo(r.data)).catch(() => undefined); }, []);
  return (
    <>
      <section className="bg-navy-900 text-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:py-24 lg:grid-cols-2 lg:items-center">
          <div>
            <p className="mb-4 inline-block rounded-full bg-white/10 px-3 py-1 text-xs font-semibold tracking-wide text-teal-100">Educational machine-learning project</p>
            <h1 className="text-4xl font-bold leading-tight text-white sm:text-5xl">Explainable cardiovascular data analytics</h1>
            <p className="mt-5 max-w-xl text-lg text-navy-100">Enter 20 health measurements and see a model estimate together with a transparent breakdown of what drove it. Built to demonstrate careful, honest machine learning, not to diagnose.</p>
            <div className="mt-8 flex flex-wrap gap-3"><Link to="/register" className="btn bg-teal-500 text-navy-950 hover:bg-teal-100">Create free account</Link><Link to="/login" className="btn border border-white/30 text-white hover:bg-white/10">Sign in</Link></div>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/5 p-6">
            <p className="text-xs font-semibold uppercase tracking-wider text-teal-100">Active model</p>
            <p className="mt-2 text-2xl font-bold">{info?.model_name ?? "Loading..."}</p>
            <dl className="mt-4 grid grid-cols-2 gap-4 text-sm"><div><dt className="text-navy-100">Version</dt><dd className="font-semibold">{info ? `v${info.version}` : "-"}</dd></div><div><dt className="text-navy-100">Training rows</dt><dd className="font-semibold">{info ? info.training_rows.toLocaleString() : "-"}</dd></div></dl>
            <p className="mt-5 rounded-lg bg-white/10 p-3 text-xs leading-relaxed text-navy-100">The training dataset has unverified provenance and appears synthetic. Reported scores describe fit to that dataset only. No clinical validation has been performed.</p>
          </div>
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-4 py-16" aria-labelledby="features">
        <h2 id="features" className="text-2xl font-bold sm:text-3xl">What is inside</h2>
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: I, title, text }) => <div key={title} className="card p-6"><div className="mb-3 inline-flex rounded-lg bg-teal-50 p-2.5 text-teal-700"><I className="h-5 w-5" aria-hidden /></div><h3 className="font-semibold">{title}</h3><p className="mt-1.5 text-sm text-slate-600">{text}</p></div>)}
        </div>
        <div className="mt-10"><EmergencyAlert /></div>
      </section>
    </>
  );
}
