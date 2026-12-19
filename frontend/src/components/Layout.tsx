import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Activity, BarChart3, History, LayoutDashboard, LogOut, Menu, Settings, Shield, User as UserIcon, X } from "lucide-react";
import clsx from "clsx";
import { Logo } from "./Logo";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-6 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between">
        <p className="max-w-xl">Educational project. Not a medical device, not a diagnosis. In an emergency call your local emergency number (India: 112).</p>
        <nav aria-label="Legal" className="flex gap-4"><Link className="hover:text-navy-900" to="/privacy">Privacy</Link><Link className="hover:text-navy-900" to="/terms">Terms</Link><Link className="hover:text-navy-900" to="/disclaimer">Medical disclaimer</Link></nav>
      </div>
    </footer>
  );
}

function SkipLink() { return <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>; }

export function PublicLayout() {
  const { user } = useAuth();
  return (
    <div className="flex min-h-screen flex-col"><SkipLink />
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
          <Link to="/" aria-label="CardioInsight AI home"><Logo /></Link>
          <nav className="flex items-center gap-2" aria-label="Primary">
            {user ? <Link className="btn btn-primary" to="/dashboard">Dashboard</Link> : <><Link className="btn btn-ghost" to="/login">Sign in</Link><Link className="btn btn-primary" to="/register">Get started</Link></>}
          </nav>
        </div>
      </header>
      <main id="main" className="flex-1"><Outlet /></main><Footer />
    </div>
  );
}

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/assessment", label: "New assessment", icon: Activity },
  { to: "/history", label: "History", icon: History },
  { to: "/insights", label: "Model insights", icon: BarChart3 },
  { to: "/profile", label: "Profile", icon: UserIcon },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { toast } = useToast();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const items = user?.role === "ADMIN" ? [...NAV, { to: "/admin", label: "Admin", icon: Shield }] : NAV;
  const out = async () => { nav("/", { replace: true }); await logout(); toast("info", "You have been signed out."); };
  const link = ({ isActive }: { isActive: boolean }) => clsx("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors", isActive ? "bg-white/10 text-white" : "text-navy-100 hover:bg-white/5 hover:text-white");
  const sidebar = (
    <nav className="flex flex-1 flex-col gap-1 px-3" aria-label="Main">
      {items.map(({ to, label, icon: I }) => <NavLink key={to} to={to} className={link} onClick={() => setOpen(false)}><I className="h-4.5 w-4.5 h-[18px] w-[18px]" aria-hidden />{label}</NavLink>)}
      <button onClick={out} className="mt-auto flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-navy-100 hover:bg-white/5 hover:text-white"><LogOut className="h-[18px] w-[18px]" aria-hidden />Sign out</button>
    </nav>
  );
  return (
    <div className="min-h-screen lg:flex"><SkipLink />
      <aside className="hidden w-64 shrink-0 flex-col bg-navy-900 py-5 lg:sticky lg:top-0 lg:flex lg:h-screen">
        <Link to="/dashboard" className="mb-6 px-5" aria-label="CardioInsight AI home (dashboard)"><Logo light /></Link>{sidebar}
        <p className="mx-5 mt-4 truncate border-t border-white/10 pt-3 text-xs text-navy-100">{user?.email}</p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
          <Link to="/dashboard" aria-label="CardioInsight AI home (dashboard)"><Logo /></Link>
          <button className="btn btn-ghost px-2" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        </header>
        {open && <div className="fixed inset-x-0 bottom-0 top-14 z-20 flex flex-col bg-navy-900 py-4 lg:hidden">{sidebar}</div>}
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8"><Outlet /></main>
        <Footer />
      </div>
    </div>
  );
}
