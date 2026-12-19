import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppLayout, PublicLayout } from "@/components/Layout";
import { PageSkeleton } from "@/components/ui";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ToastProvider } from "@/context/ToastContext";
import LandingPage from "@/pages/LandingPage";
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from "@/pages/AuthPages";
import { DisclaimerPage, PrivacyPage, TermsPage } from "@/pages/legal/LegalPages";
import DashboardPage from "@/pages/DashboardPage";
import AssessmentPage from "@/pages/AssessmentPage";
import { AssessmentDetailPage, UnsavedResultPage } from "@/pages/ResultPages";
import HistoryPage from "@/pages/HistoryPage";
import { ProfilePage, SettingsPage } from "@/pages/ProfileSettings";
import InsightsPage from "@/pages/InsightsPage";

const AdminPage = lazy(() => import("@/pages/admin/AdminPage"));

function NotFound() { return <div className="mx-auto max-w-md px-4 py-24 text-center"><h1 className="text-3xl font-bold">Page not found</h1><p className="mt-2 text-slate-600">The page you are looking for does not exist.</p><a className="btn btn-primary mt-6" href="/">Go home</a></div>; }

function Protected({ admin }: { admin?: boolean }) {
  const { user, loading } = useAuth(); const loc = useLocation();
  if (loading) return <div className="p-8"><PageSkeleton /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (admin && user.role !== "ADMIN") return <Navigate to="/dashboard" replace />;
  return <AppLayout />;
}

export default function App() {
  return (
    <BrowserRouter><ToastProvider><AuthProvider>
      <Routes>
        <Route element={<PublicLayout />}><Route path="/" element={<LandingPage />} /><Route path="/privacy" element={<PrivacyPage />} /><Route path="/terms" element={<TermsPage />} /><Route path="/disclaimer" element={<DisclaimerPage />} /></Route>
        <Route path="/login" element={<LoginPage />} /><Route path="/register" element={<RegisterPage />} /><Route path="/forgot-password" element={<ForgotPasswordPage />} /><Route path="/reset-password" element={<ResetPasswordPage />} /><Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route element={<Protected />}>
          <Route path="/dashboard" element={<DashboardPage />} /><Route path="/assessment" element={<AssessmentPage />} /><Route path="/result" element={<UnsavedResultPage />} />
          <Route path="/assessments/:id" element={<AssessmentDetailPage />} /><Route path="/history" element={<HistoryPage />} /><Route path="/insights" element={<InsightsPage />} />
          <Route path="/profile" element={<ProfilePage />} /><Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route element={<Protected admin />}><Route path="/admin" element={<Suspense fallback={<PageSkeleton />}><AdminPage /></Suspense>} /></Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AuthProvider></ToastProvider></BrowserRouter>
  );
}
