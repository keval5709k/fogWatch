import { Link, NavLink, Outlet } from 'react-router-dom';
import { Bell, CloudFog, Compass } from 'lucide-react';

export function Layout() {
  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
      isActive
        ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30'
        : 'text-slate-300 hover:bg-navy-800 hover:text-white'
    }`;

  return (
    <div className="flex min-h-screen flex-col bg-navy-950 text-slate-100">
      <header className="sticky top-0 z-20 border-b border-navy-800 bg-navy-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <CloudFog className="h-5 w-5" />
            </span>
            <div>
              <span className="block text-base font-semibold tracking-tight text-white">
                FogWatch
              </span>
              <span className="block text-[11px] uppercase tracking-wider text-slate-400">
                Airport Disruption Intelligence
              </span>
            </div>
          </Link>

          <nav className="flex items-center gap-2">
            <NavLink to="/" end className={navLinkClass}>
              <Compass className="h-4 w-4" />
              Airports
            </NavLink>
            <NavLink to="/airports/VIDP" className={navLinkClass}>
              Dashboard
            </NavLink>
            <NavLink to="/trips/new" className={navLinkClass}>
              <Bell className="h-4 w-4" />
              Trip Alerts
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t border-navy-800 bg-navy-900/50 py-4 text-xs text-slate-400">
        <div className="mx-auto flex max-w-7xl flex-col gap-1 px-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <span>FogWatch — METAR-derived disruption heuristics (not aviation operating minima).</span>
          <span>Always verify official flight status with your airline.</span>
        </div>
      </footer>
    </div>
  );
}
