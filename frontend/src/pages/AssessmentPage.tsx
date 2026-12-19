import { useEffect, useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import clsx from "clsx";
import { Button, Card, EmergencyAlert, ErrorState, Field, PageHeader, PageSkeleton, TextInput } from "@/components/ui";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { api, toFriendlyError } from "@/lib/api";
import { clearDraft, loadDraft, saveDraft } from "@/lib/draft";
import { useFormSchema } from "@/lib/hooks";
import { buildAssessmentSchema } from "@/lib/schema";
import type { FeatureMeta, Prediction } from "@/lib/types";

type Values = Record<string, number | undefined>;

function Choice({ name, meta, value, onChange, error }: { name: string; meta: FeatureMeta; value: number | undefined; onChange: (v: number) => void; error?: string }) {
  const opts = Object.entries(meta.values!);
  return (
    <fieldset aria-describedby={`${name}-hint`}>
      <legend className="label">{meta.label}</legend>
      <div className={clsx("grid gap-2", opts.length > 2 ? "sm:grid-cols-2" : "grid-cols-2")} role="radiogroup">
        {opts.map(([v, text]) => {
          const on = value === Number(v);
          return (
            <label key={v} className={clsx("flex min-h-[2.5rem] cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors focus-within:ring-2 focus-within:ring-teal-600", on ? "border-teal-600 bg-teal-50 font-medium text-teal-800" : "border-slate-300 bg-white hover:bg-slate-50", error && !on && "border-danger-500")}>
              <input type="radio" className="h-4 w-4 accent-teal-700" name={name} value={v} checked={on} onChange={() => onChange(Number(v))} />{text}
            </label>
          );
        })}
      </div>
      <p id={`${name}-hint`} className="mt-1 text-xs text-slate-500">{meta.help}</p>
      {error && <p role="alert" className="mt-1 text-xs font-medium text-danger-600">{error}</p>}
    </fieldset>
  );
}

export default function AssessmentPage() {
  const { schema, error } = useFormSchema();
  if (error) return <ErrorState message={error} />;
  if (!schema) return <PageSkeleton />;
  return <Wizard schema={schema} />;
}

function Wizard({ schema }: { schema: NonNullable<ReturnType<typeof useFormSchema>["schema"]> }) {
  const { user } = useAuth(); const nav = useNavigate(); const { toast } = useToast();
  const zodSchema = useMemo(() => buildAssessmentSchema(schema), [schema]);
  const draft = useMemo(() => (user ? loadDraft(user.id) : null), [user]);
  const [step, setStep] = useState(draft?.step ?? 0);
  const [keepDraft, setKeepDraft] = useState(!!draft);
  const [save, setSave] = useState(false); const [consent, setConsent] = useState(false);
  const [submitting, setSubmitting] = useState(false); const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<Values>({ resolver: zodResolver(zodSchema) as never, defaultValues: draft?.values ?? {}, mode: "onTouched" });
  const { register, control, trigger, handleSubmit, watch, setError, formState: { errors } } = form;
  const steps = schema.steps; const last = step === steps.length - 1;

  const values = watch();
  useEffect(() => { if (user && keepDraft) saveDraft(user.id, { values, step }); }, [values, step, keepDraft, user]);

  const next = async () => { if (await trigger(steps[step].fields as never)) { setStep((s) => s + 1); window.scrollTo({ top: 0 }); } };
  const submit = handleSubmit(async (v) => {
    setServerError(null);
    if (save && !consent) { setServerError("Tick the consent box to store this assessment, or switch off saving."); return; }
    setSubmitting(true);
    try {
      const r = await api.post<Prediction>("/predictions", { inputs: v, save, consent_to_store: save && consent });
      if (user) clearDraft(user.id);
      toast("success", save ? "Assessment saved to your private history." : "Assessment complete. Nothing was stored.");
      if (r.data.id) nav(`/assessments/${r.data.id}`, { replace: true });
      else nav("/result", { state: { result: r.data }, replace: true });
    } catch (e) {
      const fe = toFriendlyError(e);
      Object.entries(fe.fields ?? {}).forEach(([k, m]) => { setError(k as never, { message: m }); });
      const bad = steps.findIndex((s) => s.fields.some((f) => fe.fields?.[f])); if (bad >= 0) setStep(bad);
      setServerError(fe.message);
    } finally { setSubmitting(false); }
  }, () => { const bad = steps.findIndex((s) => s.fields.some((f) => errors[f])); if (bad >= 0) setStep(bad); });

  const cur = steps[step];
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="New assessment" subtitle="Four short steps. Every value is checked against the range the model was trained on." />
      <ol className="mb-6 grid grid-cols-4 gap-2" aria-label="Progress">
        {steps.map((s, i) => (
          <li key={s.id} className="min-w-0" aria-current={i === step ? "step" : undefined}>
            <div className={clsx("h-1.5 rounded-full", i <= step ? "bg-teal-600" : "bg-slate-200")} />
            <p className={clsx("mt-2 flex items-center gap-1.5 truncate text-xs font-medium", i === step ? "text-navy-900" : "text-slate-500")}>
              {i < step ? <Check className="h-3.5 w-3.5 text-mint-600" aria-hidden /> : <span>{i + 1}.</span>}<span className="hidden truncate sm:inline">{s.title}</span></p>
          </li>))}
      </ol>
      <Card className="p-5 sm:p-7">
        <form onSubmit={(e) => { e.preventDefault(); if (last) submit(e); else next(); }} noValidate>
          <h2 className="text-lg font-semibold">Step {step + 1} of {steps.length}: {cur.title}</h2>
          {step === 2 && <div className="mt-4"><EmergencyAlert /></div>}
          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            {cur.fields.map((name) => {
              const meta = schema.features[name]; const err = (errors[name] as { message?: string } | undefined)?.message;
              if (meta.type === "numeric") return (
                <Field key={name} label={`${meta.label}${meta.unit ? ` (${meta.unit.includes("–") ? "scale " + meta.unit : meta.unit})` : ""}`} htmlFor={name} error={err} hint={`${meta.help} Allowed: ${meta.min}–${meta.max}.`}>
                  <TextInput id={name} type="number" inputMode={meta.step === 1 ? "numeric" : "decimal"} step={meta.step} min={meta.min} max={meta.max} invalid={!!err} {...register(name, { setValueAs: (v) => (v === "" || v == null ? undefined : Number(v)) })} />
                </Field>);
              return <div key={name} className={meta.type === "nominal" ? "sm:col-span-2" : ""}><Controller control={control} name={name} render={({ field }) => <Choice name={name} meta={meta} value={field.value} onChange={field.onChange} error={err} />} /></div>;
            })}
          </div>
          {last && (
            <div className="mt-6 space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
              <label className="flex items-start gap-2"><input type="checkbox" className="mt-1 h-4 w-4 accent-teal-700" checked={save} onChange={(e) => setSave(e.target.checked)} /><span><strong>Save this assessment to my private history</strong><br /><span className="text-slate-600">Otherwise the result is shown once and nothing is stored.</span></span></label>
              {save && <label className="ml-6 flex items-start gap-2"><input type="checkbox" className="mt-1 h-4 w-4 accent-teal-700" checked={consent} onChange={(e) => setConsent(e.target.checked)} /><span>I consent to CardioInsight AI storing these health values and the model output in my account until I delete them. I can withdraw consent or delete data in Settings.</span></label>}
            </div>)}
          {serverError && <p role="alert" className="mt-4 rounded-lg bg-danger-50 px-3 py-2 text-sm text-danger-700">{serverError}</p>}
          <div className="mt-6 flex items-center justify-between gap-3">
            <Button type="button" variant="secondary" disabled={step === 0} onClick={() => setStep((s) => s - 1)}><ArrowLeft className="h-4 w-4" />Back</Button>
            {last ? <Button type="submit" variant="accent" loading={submitting}>Get model estimate</Button> : <Button type="submit">Next<ArrowRight className="h-4 w-4" /></Button>}
          </div>
        </form>
      </Card>
      <label className="mt-4 flex items-start gap-2 text-sm text-slate-600"><input type="checkbox" className="mt-1 h-4 w-4 accent-teal-700" checked={keepDraft} onChange={(e) => { setKeepDraft(e.target.checked); if (!e.target.checked && user) clearDraft(user.id); }} />
        <span>Save my progress on this device so I can finish later. It stays in this browser only and is never sent to the server.</span></label>
    </div>
  );
}
