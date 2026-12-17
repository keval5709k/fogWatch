import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { DataState } from '../components/DataState';
import { ApiError, api } from '../services/api';
import type { TripRecord } from '../types/api';

export function TripStatusPage() {
  const { id } = useParams<{ id: string }>();
  const [trip, setTrip] = useState<TripRecord | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'unavailable' | 'error'>('loading');
  const [message, setMessage] = useState('');

  const loadTrip = useCallback(async () => {
    if (!id) {
      setStatus('error');
      setMessage('Missing trip ID.');
      return;
    }

    setStatus('loading');
    try {
      const data = await api.getTrip(id);
      setTrip(data);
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

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-bold text-white">Trip Status</h1>
      {status === 'loading' && (
        <DataState variant="loading" title="Loading trip" description="Retrieving trip record." />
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
        <div className="rounded-2xl border border-navy-800 bg-navy-900/80 p-5 text-sm space-y-2">
          <div className="flex justify-between">
            <span className="text-slate-400">Route</span>
            <span className="font-mono text-white">
              {trip.departureAirport} → {trip.arrivalAirport}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Alert Subscription</span>
            <span className="text-slate-200">{trip.snsSubscriptionStatus}</span>
          </div>
        </div>
      )}
    </div>
  );
}
