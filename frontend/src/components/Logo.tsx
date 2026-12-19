export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden><rect width="64" height="64" rx="14" fill="#0B1F3A" />
      <path d="M8 34h12l5-14 8 26 6-18 4 6h13" fill="none" stroke="#5EEAD4" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
  );
}
export const Logo = ({ light }: { light?: boolean }) => (
  <span className="inline-flex items-center gap-2.5"><LogoMark /><span className={`text-lg font-bold tracking-tight ${light ? "text-white" : "text-navy-900"}`}>CardioInsight <span className="text-teal-600">AI</span></span></span>
);
