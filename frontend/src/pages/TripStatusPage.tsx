import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Copy, Info, Plane, Trash2 } from 'lucide-react';
import { DataState } from '../components/DataState';
import { ApiError, api } from '../services/api';
import type { TripRecord, WeatherObservation } from '../types/api';

const MANAGE_TOKEN_STORAGE_PREFIX = 'fogwatch_manage_token_';

export function TripStatusPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [trip, setTrip] = useState<TripRecord | null>(null);
  const [weather, setWeather] = useState<WeatherObservation | null>(null);
  const [history, setHistory] = useState<WeatherObservation[]>([]);
  const [status, setStatus] = useState<'loading' | 'ready' | 'unavailable' | 'error'>('loading');
  const [message, setMessage] = useState('');
  const [copiedUrl, setCopiedUrl] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const privateManageToken = (() => {
    if (!id) return null;
    try {
      return sessionStorage.getItem(`${MANAGE_TOKEN_STORAGE_PREFIX}${id}`);
    } catch {
      return null;
    }
  })();

  const loadTrip = useCallback(async () => {
    if (!id) {
      setStatus('error');
      setMessage('Missing trip ID.');
      return;
    }

    setStatus('loading');
    try {
      const tripData = await api.getTrip(id);
      setTrip(tripData);
      const [wRes, hRes] = await Promise.all([
        api.getAirportWeather(tripData.departureAirport),
        api.getAirportHistory(tripData.departureAirport),
      ]);
      setWeather(wRes);
      setHistory(hRes.observations);
      setStatus('ready');
    } catch (err) {
      if (err instanceof ApiError && err.code === 'UNCONFIGURED') {
        setStatus('unavailable');
        setMessage(err.message);
      } else {
        setStatus('error');
        setMessage(err instanceof Error ? err.message : 'Unable to load trip.');
      }
    }
  }, [id]);

  useEffect(() => {
    void loadTrip();
  }, [loadTrip]);

  async function handleDelete() {
    if (!id || !privateManageToken) return;
    setDeleting(true);
    try {
      await api.deleteTrip(id, privateManageToken);
      try {
        sessionStorage.removeItem(`${MANAGE_TOKEN_STORAGE_PREFIX}${id}`);
      } catch {
        // ignore
      }
      navigate('/');
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Failed to delete trip.');
      setDeleting(false);
    }
  }

  const shareUrl = typeof window !== 'undefined' ? window.location.href : '';
  const chartData = [...history]
    .sort((a, b) => (a.observedAt ?? '').localeCompare(b.observedAt ?? ''))
    .map((obs) => ({
      time: obs.observedAt ? obs.observedAt.slice(11, 16) + 'Z' : '—',
      riskScore: obs.riskScore,
    }));

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sky-400">
            Shareable Trip Status
          </p>
          <h1 className="text-2xl font-bold text-white">Departure Weather Monitor</h1>
        </div>
        {shareUrl && (
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard.writeText(shareUrl);
              setCopiedUrl(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-xs font-medium text-slate-200 hover:border-sky-400/50"
          >
            <Copy className="h-3.5 w-3.5 text-sky-400" />
            {copiedUrl ? 'Share Link Copied' : 'Copy Shareable URL'}
          </button>
        )}
      </div>

      {status === 'loading' && (
        <DataState
          variant="loading"
          title="Loading trip"
          description="Retrieving trip record and departure airport telemetry."
        />
      )}
      {status === 'unavailable' && (
        <DataState variant="unavailable" title="API not configured" description={message} />
      )}
      {status === 'error' && (
        <DataState
          variant="error"
          title="Unable to load trip"
          description={message}
          onRetry={() => void loadTrip()}
        />
      )}

      {status === 'ready' && trip && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-2.5 text-sm">
              <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-slate-400">
                <Plane className="h-4 w-4 text-sky-400" />
                Route & Flight Details
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Route</span>
                <span className="font-mono font-semibold text-white">
                  {trip.departureAirport} → {trip.arrivalAirport}
                </span>
              </div>
              {trip.flightNumber && (
                <div className="flex justify-between">
                  <span className="text-slate-400">Flight</span>
                  <span className="font-mono text-slate-200">{trip.flightNumber}</span>
                </div>
              )}
              {trip.flightDate && (
                <div className="flex justify-between">
                  <span className="text-slate-400">Date</span>
                  <span className="text-slate-200">{trip.flightDate}</span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-400">Monitor Status</span>
                <span className="text-emerald-400">{trip.status}</span>
              </div>
            </div>

            <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-2.5 text-sm">
              <p className="text-xs uppercase tracking-wider text-slate-400">
                Departure Risk ({trip.departureAirport})
              </p>
              <div className="flex items-baseline gap-2">
                <span className="text-4xl font-bold text-white">{weather?.riskScore ?? '—'}</span>
                <span className="text-sm text-slate-300">{weather?.riskLevel ?? 'Unavailable'}</span>
              </div>
              <p className="text-xs text-slate-400">
                Freshness: {weather?.dataStatus ?? 'unavailable'} · Observed:{' '}
                {weather?.observedAt ?? 'Unknown'}
              </p>
              <Link
                to={`/airports/${trip.departureAirport}`}
                className="inline-block text-xs font-medium text-sky-400 hover:text-sky-300"
              >
                View full {trip.departureAirport} dashboard →
              </Link>
            </div>
          </div>

          <div className="flex items-start gap-2 rounded-xl border border-navy-800 bg-navy-900/50 p-3 text-xs text-slate-400">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
            <span>
              Destination weather ({trip.arrivalAirport}) is not monitored. Email and management
              credentials are never exposed on shareable trip pages.
            </span>
          </div>

          <section className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5">
            <h2 className="mb-3 text-sm font-semibold text-white">
              {trip.departureAirport} Weather Risk History
            </h2>
            <div className="h-64 w-full">
              {chartData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1b3152" />
                    <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} />
                    <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={12} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0b1526',
                        borderColor: '#1b3152',
                        color: '#f1f5f9',
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="riskScore"
                      stroke="#38bdf8"
                      fill="#38bdf8"
                      fillOpacity={0.2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-slate-400">
                  No historical observations recorded yet.
                </div>
              )}
            </div>
          </section>

          {privateManageToken && (
            <div className="flex justify-end">
              <button
                type="button"
                disabled={deleting}
                onClick={() => void handleDelete()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-950/30 px-3.5 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-950/50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                {deleting ? 'Deleting...' : 'Cancel & Delete Trip'}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
