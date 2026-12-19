import type { ReactNode } from "react";
const Doc = ({ title, updated, children }: { title: string; updated: string; children: ReactNode }) => (
  <article className="mx-auto max-w-3xl px-4 py-12"><h1 className="text-3xl font-bold">{title}</h1><p className="mt-1 text-sm text-slate-500">Last updated {updated}</p>
    <div className="mt-6 space-y-4 text-[15px] leading-relaxed text-slate-700 [&_h2]:mt-8 [&_h2]:text-xl [&_h2]:font-semibold [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-6">{children}</div></article>
);
const Note = () => <p className="rounded-lg bg-warn-50 p-3 text-sm text-warn-700">This document is a project template written for an educational application. It has not been reviewed by a lawyer and must not be relied on as legal advice or as proof of legal compliance.</p>;

export function PrivacyPage() { return (
  <Doc title="Privacy Policy" updated="18 December 2026"><Note />
    <h2>What we collect</h2><ul><li><strong>Account data:</strong> name, email address, a password hash (never the password), and your consent records.</li><li><strong>Assessment data:</strong> the 20 health inputs and the model output, stored only if you tick the consent box when saving.</li><li><strong>Security logs:</strong> an audit trail of sign-ins and data actions with a hashed (not raw) IP address.</li><li><strong>Monitoring:</strong> an anonymous record of each prediction (time, model version, probability) with no user ID and no inputs.</li></ul>
    <h2>Why</h2><p>To provide your account, show your private history, generate your reports and keep the service secure. Data is not sold or used for advertising.</p>
    <h2>Consent and your choices</h2><p>Saving assessments is opt-in and per submission. You may withdraw consent in Settings, delete individual assessments or your whole history, download all your data as JSON, and delete your account, which permanently removes your profile, assessments and sessions.</p>
    <h2>Retention</h2><p>Assessments are kept until you delete them or your account. Anonymous monitoring records and audit entries (which contain a random identifier, not your name or email) may be kept for service integrity.</p>
    <h2>Indian data-protection law (DPDP)</h2><p>The product is designed around DPDP-style principles: notice, purpose limitation, explicit consent, access, erasure and data minimisation. Formal compliance (for example appointing a grievance officer, retention schedules and processor agreements) requires legal review by the operator before real use.</p>
    <h2>Security</h2><p>Passwords are hashed with Argon2id, sessions use short-lived tokens in HTTP-only cookies, and access to each record is enforced on the server by owner.</p>
    <h2>Contact</h2><p>The operator of this deployment should insert a contact and grievance address here.</p>
  </Doc>); }
export function TermsPage() { return (
  <Doc title="Terms and Conditions" updated="18 December 2026"><Note />
    <h2>Educational use</h2><p>CardioInsight AI is an educational and portfolio project. It is provided "as is", without warranties of any kind.</p>
    <h2>No medical advice</h2><p>Nothing in the application is medical advice, diagnosis or treatment. Do not use it to make or delay healthcare decisions.</p>
    <h2>Your account</h2><ul><li>Provide accurate information and keep your password confidential.</li><li>Do not attempt to access other users' data or disrupt the service.</li><li>We may suspend accounts that violate these terms.</li></ul>
    <h2>Limitation of liability</h2><p>To the extent permitted by law, the operators are not liable for losses arising from use of the application or reliance on model output.</p>
    <h2>Changes</h2><p>These terms may be updated; continued use means acceptance of the updated terms.</p>
  </Doc>); }
export function DisclaimerPage() { return (
  <Doc title="Medical Disclaimer" updated="18 December 2026">
    <p className="rounded-lg border border-warn-500/40 bg-warn-50 p-4 text-warn-700"><strong>Emergency:</strong> if you have chest pain, severe difficulty breathing, fainting or other symptoms that may be serious, get immediate medical attention (in India call 112) rather than waiting for an application result.</p>
    <h2>What the output is</h2><p>The probability shown is a statistical estimate from a machine-learning model for the values you enter. It is not a diagnosis, not a clinically established risk category, and not a substitute for professional care.</p>
    <h2>Known limitations</h2><ul><li>The model was trained on a dataset of unverified provenance that appears to be synthetic.</li><li>It was evaluated only on a held-out part of that dataset. There is no external or clinical validation, so reported accuracy says nothing about real patients.</li><li>Only 20 inputs are considered; many important factors are not.</li><li>Feature explanations describe the model's calculation, not medical causes, and do not predict how any change in your health or habits would change your risk.</li></ul>
    <h2>What to do</h2><p>Discuss any health concern, and any result you are unsure about, with a qualified healthcare professional.</p>
  </Doc>); }
