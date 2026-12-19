import { Link } from "react-router-dom";
import { ArrowRight, MailWarning } from "lucide-react";
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, PageSkeleton, Stat } from "@/components/ui";
import { ContributionChart, FrequencyChart, TrendChart } from "@/components/charts";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, toFriendlyError } from "@/lib/api";
import { fmtDate, fmtDateTime, pct } from "@/lib/format";
import { useFetch } from "@/lib/hooks";
import type { ResendResult, Stats } from "@/lib/types";

export default function DashboardPage() {
  const { user, refreshUser } = useAuth(); const { toast } = useToast();
  const { data, loading, error, reload } = useFetch<Stats>("/predictions/stats");
  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "Could not load your dashboard."} onRetry={reload} />;
  const resend = async () => {
    try {
      const { data: res } = await api.post<ResendResult>("/auth/resend-verification");
      if (res.delivery === "sent") toast("success", res.detail);
      else { toast("info", res.detail); if (res.delivery === "already_verified") refreshUser(); }
    } catch (e) { toast("error", toFriendlyError(e).message); }
  };
  const first = user?.full_name.split(" ")[0];
  return (
    <>
      <PageHeader title={`Welcome, ${first}`} subtitle="Your private overview. Only you can see this data." actions={<Link className="btn btn-accent" to="/assessment">New assessment</Link>} />
      {user && !user.email_verified && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-warn-500/40 bg-warn-50 p-4 text-sm text-warn-700" role="status"><MailWarning className="h-5 w-5" aria-hidden /><span className="flex-1">Your email address is not verified yet.</span><Button variant="secondary" onClick={resend}>Resend verification email</Button></div>)}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Saved assessments" value={data.total_assessments} note={data.first_assessment_at ? `Since ${fmtDate(data.first_assessment_at)}` : "None yet"} />
        <Stat label="Positive model outputs" value={data.positive_outputs} note="At or above the model threshold" />
        <Stat label="Average model probability" value={data.average_probability == null ? "-" : pct(data.average_probability)} note="Across saved assessments" />
        <Card className="p-5"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Account</p><p className="mt-2 truncate font-semibold text-navy-900">{user?.full_name}</p><p className="truncate text-xs text-slate-500">{user?.email}</p><div className="mt-2 flex gap-1.5"><Badge tone={user?.email_verified ? "green" : "amber"}>{user?.email_verified ? "Verified" : "Unverified"}</Badge><Badge tone="navy">{user?.role}</Badge></div></Card>
      </div>
      {data.total_assessments === 0 ? (
        <Card className="mt-6"><EmptyState title="No saved assessments yet" text="Complete an assessment and choose to save it to see your history, trends and contribution summaries here." action={<Link className="btn btn-primary" to="/assessment">Start an assessment</Link>} /></Card>
      ) : (
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <Card className="p-6 lg:col-span-2"><h2 className="font-semibold">Model output over time</h2><p className="mb-3 mt-1 text-xs text-slate-500">{data.trend_note}</p><TrendChart data={data.trend} /></Card>
          <Card className="p-6"><h2 className="font-semibold">Latest assessment</h2>{data.latest && <>
            <p className="mt-3 text-3xl font-bold text-navy-900">{data.latest.probability_display}</p><div className="mt-1"><Badge tone={data.latest.prediction ? "amber" : "teal"}>{data.latest.prediction_label}</Badge></div>
            <p className="mt-3 text-xs text-slate-500">{fmtDateTime(data.latest.created_at)} · model v{data.latest.model_version}</p>
            <Link className="btn btn-secondary mt-4 w-full" to={`/assessments/${data.latest.id}`}>View details<ArrowRight className="h-4 w-4" /></Link></>}</Card>
          <Card className="p-6"><h2 className="font-semibold">Assessments per month</h2><div className="mt-3"><FrequencyChart data={data.frequency} /></div></Card>
          <Card className="p-6 lg:col-span-2"><h2 className="font-semibold">Inputs that most influenced the model across your assessments</h2><p className="mb-2 mt-1 text-xs text-slate-500">Average contribution per input. Describes the model's calculation, not medical causes.</p>
            <ContributionChart items={data.feature_contributions.map((c) => ({ feature: c.feature, label: c.label, value_display: "avg", shap: c.mean_signed_contribution, direction: "neutral", sentence: "" }))} top={8} /></Card>
        </div>)}
    </>
  );
}
