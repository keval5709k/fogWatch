export type RiskLevel = 'Low' | 'Moderate' | 'High' | 'Severe';
export type DataStatus = 'fresh' | 'valid' | 'stale' | 'incomplete' | 'unavailable';

export interface AirportInfo {
  code: string;
  name: string;
  city: string;
}

export interface WeatherObservation {
  airportCode: string;
  observedAt: string | null;
  visibility: number | null;
  weather: string | null;
  cloudCeiling: number | null;
  windSpeed: number | null;
  windGust: number | null;
  riskScore: number | null;
  riskLevel: RiskLevel | null;
  trend?: 'improving' | 'stable' | 'deteriorating' | 'unknown';
  confidence?: 'high' | 'medium' | 'low';
  rawMetar: string | null;
  dataStatus: DataStatus;
}

export interface AirportHistoryResponse {
  airportCode: string;
  observations: WeatherObservation[];
}

export interface GuidanceResponse {
  airportCode: string;
  summary: string;
  reasons: string[];
  recommendations: string[];
  disclaimer: string;
  source: 'bedrock' | 'deterministic';
  riskScore?: number | null;
  riskLevel?: RiskLevel | null;
  dataStatus?: DataStatus;
}

export interface CreateTripRequest {
  departureAirport: string;
  arrivalAirport: string;
  email: string;
  flightNumber?: string;
  flightDate?: string;
}

export interface TripRecord {
  tripId: string;
  departureAirport: string;
  arrivalAirport: string;
  flightNumber?: string;
  flightDate?: string;
  status: string;
  createdAt: string;
}

export interface CreateTripResponse {
  trip: TripRecord;
  manageToken: string;
  notificationStatus: string;
  notificationMessage: string;
}

export const SUPPORTED_AIRPORTS: AirportInfo[] = [
  { code: 'VIDP', name: 'Indira Gandhi International', city: 'New Delhi' },
  { code: 'VAAH', name: 'Sardar Vallabhbhai Patel International', city: 'Ahmedabad' },
  { code: 'VABB', name: 'Chhatrapati Shivaji Maharaj International', city: 'Mumbai' },
  { code: 'VOBL', name: 'Kempegowda International', city: 'Bengaluru' },
  { code: 'VOMM', name: 'Chennai International', city: 'Chennai' },
  { code: 'VOHS', name: 'Rajiv Gandhi International', city: 'Hyderabad' },
  { code: 'VECC', name: 'Netaji Subhas Chandra Bose International', city: 'Kolkata' },
];
