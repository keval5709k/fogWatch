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
import {
  Activity,
  BellRing,
  Clock,
  Cloud,
  CloudFog,
  Eye,
  Minus,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Wind,
} from 'lucide-react';
import { DataState } from '../components/DataState';
import { ApiError, api } from '../services/api';
import {
  SUPPORTED_AIRPORTS,
  type GuidanceResponse,
  type RiskLevel,
  type WeatherObservation,
} from '../types/api';

type LoadStatus = 'loading' | 'ready' | 'unavailable' | 'error';

function riskBadgeClass(level: RiskLevel | null | undefined): string {
  switch (level) {
    case 'Severe':
      return 'bg-rose-500/15 text-rose-300 ring-rose-500/40';
    case 'High':
      return 'bg-orange-500/15 text-orange-300 ring-orange-500/40';
    case 'Moderate':
      return 'bg-amber-500/15 text-amber-300 ring-amber-500/40';
    case 'Low':
      return 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/40';
    default:
      return 'bg-slate-500/15 text-slate-300 ring-slate-500/40';
  }
}

function leaveHomeGuidance(latest: WeatherObservation | null) {
  if (!latest || ['stale', 'incomplete', 'unavailable'].includes(latest.dataStatus) || !latest.riskLevel) {
    return {
      headline: 'Check official flight status',
      explanation: latest?.dataStatus === 'stale'
        ? 'The latest METAR observation is stale and may not reflect current airport conditions.'
        : 'Current airport weather information is unavailable or incomplete for travel guidance.',
      action: 'Confirm your flight status with your airline before leaving home. Follow your scheduled airport arrival time unless your airline advises otherwise.',
      level: null,
    };
  }

  const explanation = latest.weather
    ? `Reported airport weather: ${latest.weather}.`
    : latest.visibility != null
      ? `METAR visibility is currently ${latest.visibility} km.`
      : 'Current METAR conditions do not include a visibility value.';

  const guidance = {
    Low: {
      headline: 'Continue your travel plans',
      action: 'Continue with your scheduled airport arrival time and monitor airline updates.',
    },
    Moderate: {
      headline: 'Check your flight before leaving',
      action: 'Confirm your flight status with your airline before leaving home. Follow your scheduled airport arrival time unless your airline advises otherwise.',
    },
    High: {
      headline: 'Contact your airline before leaving',
      action: 'Contact your airline for current flight information, then follow your scheduled airport arrival time unless advised otherwise.',
    },
    Severe: {
      headline: 'Seek official airline guidance urgently',
      action: 'Seek official airline guidance urgently and follow your scheduled airport arrival time unless the airline advises otherwise.',
    },
  } as const;

  return { ...guidance[latest.riskLevel], explanation, level: latest.riskLevel };
}

export function DashboardPage() {
  const { code } = useParams<{ code: string }>();
  const navigate = useNavigate();
  const airportCode = (code ?? 'VIDP').toUpperCase();
  const airport = SUPPORTED_AIRPORTS.find((a) => a.code === airportCode);

  const [status, setStatus] = useState<LoadStatus>('loading');
  const [errorMessage, setErrorMessage] = useState('');
  const [latest, setLatest] = useState<WeatherObservation | null>(null);
  const [history, setHistory] = useState<WeatherObservation[]>([]);
  const [guidance, setGuidance] = useState<GuidanceResponse | null>(null);
  const [guidanceLoading, setGuidanceLoading] = useState(false);
  const [guidanceError, setGuidanceError] = useState('');

  const loadDashboard = useCallback(async () => {
    if (!airport) {
      setStatus('error');
      setErrorMessage(`Unsupported airport code: ${airportCode}.`);
      return;
    }

    setStatus('loading');
    setErrorMessage('');
    setGuidance(null);
    setGuidanceError('');

    try {
      const [weatherRes, historyRes] = await Promise.all([
        api.getAirportWeather(airportCode),
        api.getAirportHistory(airportCode),
      ]);
      setLatest(weatherRes);
      setHistory(historyRes.observations);
      setStatus('ready');

      setGuidanceLoading(true);
      try {
        const guidanceRes = await api.postAirportGuidance(airportCode);
        setGuidance(guidanceRes);
      } catch (gErr) {
        setGuidanceError(
          gErr instanceof Error ? gErr.message : 'Unable to generate AI guidance.',
        );
      } finally {
        setGuidanceLoading(false);
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === 'UNCONFIGURED') {
        setStatus('unavailable');
        setErrorMessage(err.message);
      } else {
        setStatus('error');
        setErrorMessage(err instanceof Error ? err.message : 'Failed to load airport data.');
      }
    }
  }, [airport, airportCode]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const orderedHistory = [...history].sort((a, b) =>
    (a.observedAt ?? '').localeCompare(b.observedAt ?? ''),
  );
  const timelineData = orderedHistory.map((obs) => ({
    time: obs.observedAt ? obs.observedAt.slice(11, 16) + 'Z' : '—',
    fullTime: obs.observedAt ?? 'Unknown',
    riskScore: obs.riskScore,
    visibility: obs.visibility,
  }));

  const trendIcon =
    latest?.trend === 'deteriorating' ? (
      <TrendingUp className="h-4 w-4 text-rose-400" />
    ) : latest?.trend === 'improving' ? (
      <TrendingDown className="h-4 w-4 text-emerald-400" />
    ) : (
      <Minus className="h-4 w-4 text-slate-400" />
    );
  const leaveHome = leaveHomeGuidance(latest);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sky-400">
            Airport Disruption Dashboard
          </p>
          <h1 className="text-2xl font-bold text-white">
            {airportCode} {airport ? `— ${airport.city}` : ''}
          </h1>
          {airport && <p className="text-xs text-slate-400">{airport.name}</p>}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <span className="sr-only">Select airport</span>
            <select
              aria-label="Select airport"
              value={airport ? airportCode : 'VIDP'}
              onChange={(e) => navigate(`/airports/${e.target.value}`)}
              className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-sm font-medium text-white outline-none focus:border-sky-400"
            >
              {SUPPORTED_AIRPORTS.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.code} — {item.city}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {status === 'loading' && (
        <DataState
          variant="loading"
          title={`Loading ${airportCode} telemetry`}
          description="Fetching latest METAR observation, historical risk timeline, and guidance."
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
          description="The latest available METAR observation is older than the 90-minute freshness threshold."
        />
      )}

      {status === 'ready' && latest?.dataStatus === 'incomplete' && (
        <DataState
          variant="stale"
          title="Incomplete METAR telemetry"
          description="One or more measurements are missing and marked unknown (never treated as zero)."
        />
      )}

      {status === 'ready' && (
        <section className="rounded-2xl border border-sky-500/30 bg-navy-900/80 p-5 sm:p-6">
          <p className="text-xs font-semibold uppercase tracking-wider text-sky-400">Before You Leave Home</p>
          <div className="mt-3 flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
            <div className="space-y-3">
              <h2 className="text-xl font-semibold text-white">{leaveHome.headline}</h2>
              <p className="text-sm text-slate-300">{leaveHome.explanation}</p>
              <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
                <span className="text-slate-400">Current visibility: <strong className="text-white">{latest?.visibility != null ? `${latest.visibility} km` : 'Unknown'}</strong></span>
                <span className="text-slate-400">Disruption risk: <strong className={`ml-1 rounded-full px-2 py-0.5 ${riskBadgeClass(leaveHome.level)}`}>{leaveHome.level ?? 'Unknown'}</strong></span>
              </div>
              <p className="max-w-2xl text-sm text-slate-200"><span className="font-semibold text-white">Recommended action:</span> {leaveHome.action}</p>
            </div>
            <Link
              to={`/trips/new?from=${airportCode}`}
              className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-2.5 text-sm font-semibold text-navy-950 transition hover:bg-sky-400"
            >
              <BellRing className="h-4 w-4" />
              Notify me if risk increases
            </Link>
          </div>
          <p className="mt-4 border-t border-navy-800 pt-3 text-xs text-slate-400">Weather-based guidance, not official flight status.</p>
        </section>
      )}

      {/* Centerpiece: Historical Risk Timeline */}
      <section className="rounded-2xl border border-navy-800 bg-navy-900/80 p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white">Historical Risk Timeline</h2>
            <p className="text-xs text-slate-400">
              Deterministic disruption score (0–100) across distinct DynamoDB METAR timestamps
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Activity className="h-4 w-4 text-sky-400" />
            <span>{timelineData.length} observations</span>
          </div>
        </div>

        <div className="h-88 w-full">
          {status === 'ready' && timelineData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timelineData}>
                <defs>
                  <linearGradient id="riskFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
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
                  name="Risk Score"
                  stroke="#38bdf8"
                  fill="url(#riskFill)"
                  strokeWidth={2.5}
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

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Current Risk & Trend */}
        <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-xs uppercase tracking-wider text-slate-400">Current Risk</p>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${riskBadgeClass(latest?.riskLevel)}`}
            >
              {latest?.riskLevel ?? 'Unavailable'}
            </span>
          </div>

          <div className="flex items-baseline gap-2">
            <span className="text-5xl font-bold text-white">{latest?.riskScore ?? '—'}</span>
            <span className="text-sm text-slate-400">/ 100</span>
          </div>

          <div className="flex items-center justify-between border-t border-navy-800 pt-3 text-xs">
            <span className="flex items-center gap-1.5 text-slate-300">
              {trendIcon}
              Trend: <strong className="capitalize text-white">{latest?.trend ?? 'unknown'}</strong>
            </span>
            <span className="text-slate-400">
              Freshness: <strong className="capitalize text-slate-200">{latest?.dataStatus ?? 'unavailable'}</strong>
            </span>
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Clock className="h-3.5 w-3.5" />
            <span>Observed: {latest?.observedAt ?? 'Unavailable'}</span>
          </div>
        </div>

        {/* Weather Measurements & Factor Caps */}
        <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-3">
          <p className="text-xs uppercase tracking-wider text-slate-400">
            METAR Measurements & Factor Weights
          </p>
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-300">
              <Eye className="h-4 w-4 text-sky-400" />
              Visibility (max 45 pts)
            </span>
            <span className="font-mono text-white">
              {latest?.visibility != null ? `${latest.visibility} km` : 'Unknown'}
            </span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-300">
              <CloudFog className="h-4 w-4 text-sky-400" />
              Phenomena (max 25 pts)
            </span>
            <span className="font-mono text-white">{latest?.weather ?? 'None'}</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-300">
              <Cloud className="h-4 w-4 text-sky-400" />
              Cloud Ceiling (max 20 pts)
            </span>
            <span className="font-mono text-white">
              {latest?.cloudCeiling != null ? `${latest.cloudCeiling} ft` : 'No ceiling / Unknown'}
            </span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-300">
              <Wind className="h-4 w-4 text-sky-400" />
              Wind / Gust (max 10 pts)
            </span>
            <span className="font-mono text-white">
              {latest?.windSpeed != null ? `${latest.windSpeed} kt` : 'Unknown'}
              {latest?.windGust != null ? ` / G${latest.windGust} kt` : ''}
            </span>
          </div>
          {latest?.rawMetar && (
            <p className="mt-2 rounded-lg bg-navy-950 p-2 font-mono text-[11px] text-slate-400 break-all">
              {latest.rawMetar}
            </p>
          )}
        </div>

        {/* Bedrock explanation or deterministic fallback */}
        <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <p className="flex items-center gap-1.5 text-xs uppercase tracking-wider text-sky-400">
              <Sparkles className="h-3.5 w-3.5" />
              {guidance?.source === 'deterministic' ? 'Risk Guidance' : 'AI Weather Guidance'}
            </p>
            {guidance && (
              <span className="rounded bg-navy-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                {guidance.source === 'deterministic' ? 'Risk Guidance' : guidance.source}
              </span>
            )}
          </div>

          {guidanceLoading && <p className="text-sm text-slate-400">Generating explanation...</p>}
          {guidanceError && <p className="text-sm text-rose-400">{guidanceError}</p>}
          {guidance && (
            <div className="space-y-2.5 text-sm">
              <p className="font-medium text-white">{guidance.summary}</p>
              <ul className="list-disc space-y-1 pl-4 text-xs text-slate-300">
                {guidance.reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
              <ul className="list-disc space-y-1 pl-4 text-xs text-sky-200">
                {guidance.recommendations.map((rec, i) => (
                  <li key={i}>{rec}</li>
                ))}
              </ul>
              <p className="border-t border-navy-800 pt-2 text-[11px] text-slate-400">
                {guidance.disclaimer}
              </p>
            </div>
          )}
          {!guidanceLoading && !guidance && !guidanceError && (
            <p className="text-xs text-slate-400">
              Guidance appears automatically when live airport telemetry is loaded.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
