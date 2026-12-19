import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { Download, Trash2 } from "lucide-react";
import ResultView from "@/components/ResultView";
import { Button, ErrorState, Modal, PageHeader, PageSkeleton } from "@/components/ui";
import { useToast } from "@/context/ToastContext";
import { api, downloadFile, toFriendlyError } from "@/lib/api";
import { useFetch, useFormSchema } from "@/lib/hooks";
import type { Prediction } from "@/lib/types";

export function UnsavedResultPage() {
  const loc = useLocation(); const { schema } = useFormSchema();
  const result = (loc.state as { result?: Prediction } | null)?.result;
  if (!result) return <Navigate to="/assessment" replace />;
  return (<><PageHeader title="Assessment result" actions={<Link className="btn btn-secondary" to="/assessment">New assessment</Link>} /><ResultView result={result} schema={schema} /></>);
}

export function AssessmentDetailPage() {
  const { id } = useParams(); const nav = useNavigate(); const { toast } = useToast(); const { schema } = useFormSchema();
  const { data, error, loading, reload } = useFetch<Prediction>(`/predictions/${id}`);
  const [confirm, setConfirm] = useState(false); const [busy, setBusy] = useState(false);
  if (loading) return <PageSkeleton />;
  if (error || !data) return <ErrorState message={error ?? "Assessment not found."} onRetry={reload} />;
  const pdf = async () => { try { await downloadFile(`/reports/${id}/pdf`, "report.pdf"); } catch (e) { toast("error", toFriendlyError(e).message); } };
  const del = async () => { setBusy(true); try { await api.delete(`/predictions/${id}`); toast("success", "Assessment deleted."); nav("/history", { replace: true }); } catch (e) { toast("error", toFriendlyError(e).message); setBusy(false); } };
  return (
    <>
      <PageHeader title="Assessment report" subtitle="Saved to your private history." actions={<><Button variant="secondary" onClick={pdf}><Download className="h-4 w-4" />Download PDF</Button><Button variant="secondary" onClick={() => setConfirm(true)}><Trash2 className="h-4 w-4" />Delete</Button></>} />
      <ResultView result={data} schema={schema} />
      <Modal open={confirm} title="Delete this assessment?" onClose={() => setConfirm(false)}>
        <p className="text-sm text-slate-600">This permanently removes the assessment and its explanation. This cannot be undone.</p>
        <div className="mt-5 flex justify-end gap-2"><Button variant="secondary" onClick={() => setConfirm(false)}>Cancel</Button><Button variant="danger" loading={busy} onClick={del}>Delete</Button></div>
      </Modal>
    </>
  );
}
