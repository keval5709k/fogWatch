import type {
  AirportHistoryResponse,
  AirportInfo,
  CreateTripRequest,
  CreateTripResponse,
  GuidanceResponse,
  TripRecord,
  WeatherObservation,
} from '../types/api';

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  code: 'UNCONFIGURED' | 'NETWORK' | 'HTTP';

  constructor(message: string, status = 0, code: 'UNCONFIGURED' | 'NETWORK' | 'HTTP' = 'HTTP') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

export function isApiConfigured(): boolean {
  return BASE_URL.length > 0;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!isApiConfigured()) {
    throw new ApiError(
      'API base URL is not configured (set VITE_API_BASE_URL).',
      0,
      'UNCONFIGURED',
    );
  }

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError('Unable to reach FogWatch API.', 0, 'NETWORK');
  }

  if (!response.ok) {
    throw new ApiError(`Request failed with status ${response.status}.`, response.status, 'HTTP');
  }

  return (await response.json()) as T;
}

export const api = {
  getHealth: () => request<{ status: string }>('/health'),
  getAirports: () => request<{ airports: AirportInfo[] }>('/airports'),
  getAirportWeather: (code: string) =>
    request<WeatherObservation>(`/airports/${encodeURIComponent(code)}/weather`),
  getAirportHistory: (code: string) =>
    request<AirportHistoryResponse>(`/airports/${encodeURIComponent(code)}/history`),
  postAirportGuidance: (code: string) =>
    request<GuidanceResponse>(`/airports/${encodeURIComponent(code)}/guidance`, {
      method: 'POST',
    }),
  createTrip: (payload: CreateTripRequest) =>
    request<CreateTripResponse>('/trips', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getTrip: (id: string) => request<TripRecord>(`/trips/${encodeURIComponent(id)}`),
  deleteTrip: (id: string, manageToken: string) =>
    request<{ deleted: boolean }>(`/trips/${encodeURIComponent(id)}`, {
      method: 'DELETE',
      headers: { 'X-Manage-Token': manageToken },
    }),
};
