import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Clock, Eye, Wind } from 'lucide-react';
import { DataState } from '../components/DataState';
import { ApiError, api } from '../services/api';
import {
  SUPPORTED_AIRPORTS,
  type WeatherObservation,
} from '../types/api';

type LoadStatus = 'loading' | 'ready' | 'unavailable' | 'error';

export function DashboardPage() {
  const { code } = useParams<{ code: string }>();
  const navigate = useNavigate();
  const airportCode = (code ?? 'VIDP').toUpperCase();
  const isSupported = SUPPORTED_AIRPORTS.some((a) => a.code === airportCode);

  const [status, setStatus] = useState<LoadStatus>('loading');
  const [errorMessage, setErrorMessage] = useState('');
  const [latest, setLatest] = useState<WeatherObservation | null>(null);
  const [history, setHistory] = useState<WeatherObservation[]>([]);

  const loadDashboard = useCallback(async () => {
    if (!isSupported) {
      setStatus('error');
      setErrorMessage(`Unsupported airport code: ${airportCode}.`);
      return;
    }

    setStatus('loading');
    setErrorMessage('');

    try {
      const [weatherRes, historyRes] = await Promise.all([
        api.getAirportWeather(airportCode),
        api.getAirportHistory(airportCode),
      ]);
      setLatest(weatherRes);
      setHistory(historyRes.observations);
      setStatus('ready');
    } catch (err) {
      if (err instanceof ApiError && err.code === 'UNCONFIGURED') {
        setStatus('unavailable');
        setErrorMessage(err.message);
      } else {
        setStatus('error');
        setErrorMessage(err instanceof Error ? err.message : 'Failed to load airport data.');
      }
    }
  }, [airportCode, isSupported]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const timelineData = history.map((obs) => ({
    time: obs.observedAt ? new Date(obs.observedAt).toISOString().slice(11, 16) + 'Z' : '—',
    riskScore: obs.riskScore,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sky-400">
            Airport Disruption Dashboard
          </p>
          <h1 className="text-2xl font-bold text-white">{airportCode}</h1>
        </div>

        <label className="flex items-center gap-2 text-sm text-slate-300">
          <span>Airport</span>
          <select
            value={isSupported ? airportCode : 'VIDP'}
            onChange={(e) => navigate(`/airports/${e.target.value}`)}
            className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-sm font-medium text-white outline-none focus:border-sky-400"
          >
            {SUPPORTED_AIRPORTS.map((airport) => (
              <option key={airport.code} value={airport.code}>
                {airport.code} — {airport.city}
              </option>
            ))}
          </select>
        </label>
      </div>

      {status === 'loading' && (
        <DataState
          variant="loading"
          title={`Loading ${airportCode} telemetry`}
          description="Fetching latest METAR observation and historical risk timeline."
        />
      )}

      {status === 'unavailable' && (
        <DataState
          variant="unavailable"
          title="Backend API not connected"
          description={errorMessage}
        />
      )}

      {status === 'error' && (
        <DataState
          variant="error"
          title="Unable to retrieve airport weather"
          description={errorMessage}
          onRetry={() => void loadDashboard()}
        />
      )}

      {status === 'ready' && latest?.dataStatus === 'stale' && (
        <DataState
          variant="stale"
          title="Stale weather observation"
          description="The latest available METAR observation is older than the freshness threshold."
        />
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Risk Timeline — centerpiece, largest visual element */}
        <section className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Historical Risk Timeline</h2>
              <p className="text-xs text-slate-400">
                Deterministic disruption score (0–100) across distinct METAR timestamps
              </p>
            </div>
            <Activity className="h-5 w-5 text-sky-400" />
          </div>

          <div className="h-80 w-full">
            {status === 'ready' && timelineData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={timelineData}>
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
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-navy-700 text-sm text-slate-400">
                No historical risk observations available.
              </div>
            )}
          </div>
        </section>

        {/* Right summary column */}
        <aside className="space-y-4">
          <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5">
            <p className="text-xs uppercase tracking-wider text-slate-400">Current Risk</p>
            <div className="mt-2 flex items-baseline gap-3">
              <span className="text-4xl font-bold text-white">
                {latest?.riskScore ?? '—'}
              </span>
              <span className="text-sm font-medium text-slate-300">
                {latest?.riskLevel ?? 'Unavailable'}
              </span>
            </div>
            <div className="mt-3 flex items-center gap-2 text-xs text-slate-400">
              <Clock className="h-3.5 w-3.5" />
              <span>Observed: {latest?.observedAt ?? 'Unavailable'}</span>
            </div>
          </div>

          <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-3">
            <p className="text-xs uppercase tracking-wider text-slate-400">Measurements</p>
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-slate-300">
                <Eye className="h-4 w-4 text-sky-400" />
                Visibility
              </span>
              <span className="font-mono text-white">
                {latest?.visibility != null ? `${latest.visibility} km` : 'Unknown'}
              </span>
            </div>
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-slate-300">
                <Wind className="h-4 w-4 text-sky-400" />
                Wind / Gust
              </span>
              <span className="font-mono text-white">
                {latest?.windSpeed != null ? `${latest.windSpeed} kt` : 'Unknown'}
                {latest?.windGust != null ? ` / G${latest.windGust}` : ''}
              </span>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
