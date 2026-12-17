import { Link } from 'react-router-dom';
import { ArrowRight, BellRing, PlaneTakeoff, ShieldAlert } from 'lucide-react';
import { SUPPORTED_AIRPORTS } from '../types/api';

export function LandingPage() {
  return (
    <div className="space-y-10">
      <section className="rounded-2xl border border-navy-700/80 bg-gradient-to-br from-navy-900 via-navy-900 to-navy-800/70 p-6 sm:p-10">
        <div className="max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-500/30 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
            <ShieldAlert className="h-3.5 w-3.5" />
            Live METAR Risk Telemetry · Seven Indian Hubs
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Explainable airport weather disruption intelligence.
          </h1>
          <p className="text-base text-slate-300">
            Monitor deterministic fog, visibility, ceiling, and gust risk scores across major
            airports, track 7-day risk timelines, and subscribe to departure weather alerts.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              to="/airports/VIDP"
              className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-sky-400"
            >
              Open VIDP Dashboard
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/trips/new"
              className="inline-flex items-center gap-2 rounded-lg border border-navy-700 bg-navy-800 px-4 py-2.5 text-sm font-semibold text-slate-100 transition hover:border-sky-400/50"
            >
              <BellRing className="h-4 w-4 text-sky-400" />
              Monitor a Trip
            </Link>
          </div>
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white">Supported Airports</h2>
          <span className="text-xs text-slate-400">Select an ICAO hub to inspect live risk</span>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SUPPORTED_AIRPORTS.map((airport) => (
            <Link
              key={airport.code}
              to={`/airports/${airport.code}`}
              className="group flex items-center justify-between rounded-xl border border-navy-800 bg-navy-900/70 p-4 transition hover:border-sky-500/40 hover:bg-navy-900"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <PlaneTakeoff className="h-4 w-4 text-sky-400" />
                  <span className="font-mono text-base font-bold text-white">{airport.code}</span>
                </div>
                <p className="text-sm font-medium text-slate-200">{airport.city}</p>
                <p className="text-xs text-slate-400">{airport.name}</p>
              </div>
              <ArrowRight className="h-4 w-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-sky-400" />
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
