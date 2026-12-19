import { type FormEvent, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { BellRing, CheckCircle2, Copy, ExternalLink, Info, KeyRound } from 'lucide-react';
import { api } from '../services/api';
import { SUPPORTED_AIRPORTS, type CreateTripResponse } from '../types/api';

const MANAGE_TOKEN_STORAGE_PREFIX = 'fogwatch_manage_token_';

export function TripSetupPage() {
  const [searchParams] = useSearchParams();
  const initialFrom = (searchParams.get('from') ?? 'VIDP').toUpperCase();
  const validInitial = SUPPORTED_AIRPORTS.some((a) => a.code === initialFrom)
    ? initialFrom
    : 'VIDP';

  const [departureAirport, setDepartureAirport] = useState(validInitial);
  const [arrivalAirport, setArrivalAirport] = useState(validInitial === 'VABB' ? 'VIDP' : 'VABB');
  const [email, setEmail] = useState('');
  const [flightNumber, setFlightNumber] = useState('');
  const [flightDate, setFlightDate] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState<CreateTripResponse | null>(null);
  const [copiedToken, setCopiedToken] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');

    if (!SUPPORTED_AIRPORTS.some((a) => a.code === departureAirport)) {
      setError('Select a valid supported departure airport.');
      return;
    }
    if (!SUPPORTED_AIRPORTS.some((a) => a.code === arrivalAirport)) {
      setError('Select a valid supported arrival airport.');
      return;
    }
    if (!email.trim() || !email.includes('@')) {
      setError('Enter a valid email address.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.createTrip({
        departureAirport,
        arrivalAirport,
        email: email.trim(),
        flightNumber: flightNumber.trim() || undefined,
        flightDate: flightDate || undefined,
      });
      try {
        sessionStorage.setItem(`${MANAGE_TOKEN_STORAGE_PREFIX}${res.trip.tripId}`, res.manageToken);
      } catch {
        // Ignore sessionStorage restrictions
      }
      setCreated(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create trip.');
    } finally {
      setSubmitting(false);
    }
  }

  if (created) {
    const sharePath = `/trips/${created.trip.tripId}`;
    return (
      <div className="mx-auto max-w-2xl space-y-5 rounded-2xl border border-navy-800 bg-navy-900/80 p-6">
        <div className="flex items-center gap-2 text-emerald-400">
          <CheckCircle2 className="h-5 w-5" />
          <h1 className="text-xl font-bold text-white">Trip Monitoring Created</h1>
        </div>

        <div className="space-y-2 rounded-xl border border-navy-800 bg-navy-950 p-4 text-sm">
          <div className="flex justify-between">
            <span className="text-slate-400">Route</span>
            <span className="font-mono text-white">
              {created.trip.departureAirport} → {created.trip.arrivalAirport}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Notification Status</span>
            <span className="text-sky-300">{created.notificationStatus}</span>
          </div>
          <p className="pt-1 text-xs text-slate-300">{created.notificationMessage}</p>
        </div>

        <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-4 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
            <KeyRound className="h-4 w-4" />
            Private Management Token (shown once — never share in public URLs)
          </div>
          <div className="flex items-center justify-between gap-2 rounded bg-navy-950 px-3 py-2 font-mono text-xs text-slate-200">
            <span className="truncate">{created.manageToken}</span>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(created.manageToken);
                setCopiedToken(true);
              }}
              className="inline-flex shrink-0 items-center gap-1 text-sky-400 hover:text-sky-300"
            >
              <Copy className="h-3.5 w-3.5" />
              {copiedToken ? 'Copied' : 'Copy'}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <Link
            to={sharePath}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-sky-400"
          >
            Open Shareable Trip Page
            <ExternalLink className="h-4 w-4" />
          </Link>
          <button
            type="button"
            onClick={() => {
              setCreated(null);
              setCopiedToken(false);
            }}
            className="rounded-lg border border-navy-700 bg-navy-800 px-4 py-2 text-sm text-slate-200 hover:border-sky-400/50"
          >
            Create Another
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Monitor a Departure Trip</h1>
        <p className="mt-1 text-sm text-slate-400">
          Subscribe to departure-airport weather escalation alerts via AWS SNS email.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-sky-500/25 bg-sky-950/20 p-3.5 text-xs text-sky-200">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
        <span>
          Only <strong>departure airport</strong> weather is monitored. Arrival airport is stored for
          route context only.
        </span>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-950/30 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4 rounded-2xl border border-navy-800 bg-navy-900/80 p-6"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1.5 text-sm">
            <span className="text-slate-300">Departure Airport *</span>
            <select
              value={departureAirport}
              onChange={(e) => setDepartureAirport(e.target.value)}
              className="w-full rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-sky-400"
            >
              {SUPPORTED_AIRPORTS.map((a) => (
                <option key={a.code} value={a.code}>
                  {a.code} — {a.city}
                </option>
              ))}
            </select>
          </label>

          <label className="block space-y-1.5 text-sm">
            <span className="text-slate-300">Arrival Airport *</span>
            <select
              value={arrivalAirport}
              onChange={(e) => setArrivalAirport(e.target.value)}
              className="w-full rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-sky-400"
            >
              {SUPPORTED_AIRPORTS.map((a) => (
                <option key={a.code} value={a.code}>
                  {a.code} — {a.city}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className="block space-y-1.5 text-sm">
          <span className="text-slate-300">Alert Email *</span>
          <input
            type="email"
            required
            placeholder="passenger@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-sky-400"
          />
        </label>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1.5 text-sm">
            <span className="text-slate-300">Flight Number (optional)</span>
            <input
              type="text"
              placeholder="e.g. AI101"
              value={flightNumber}
              onChange={(e) => setFlightNumber(e.target.value)}
              className="w-full rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-sky-400"
            />
          </label>

          <label className="block space-y-1.5 text-sm">
            <span className="text-slate-300">Flight Date (optional)</span>
            <input
              type="date"
              value={flightDate}
              onChange={(e) => setFlightDate(e.target.value)}
              className="w-full rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-white outline-none focus:border-sky-400"
            />
          </label>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-sky-400 disabled:opacity-60"
        >
          <BellRing className="h-4 w-4" />
          {submitting ? 'Creating Trip...' : 'Create Monitored Trip'}
        </button>
      </form>
    </div>
  );
}
