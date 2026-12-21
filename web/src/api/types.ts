/** Client-side mirror of the OpenAPI contracts (api/*.openapi.yaml). */
export type TravelMode = 'walking' | 'cycling' | 'ebike';
export type Priority = 'fastest' | 'cleanest' | 'balanced';
export type AqLevel = 'good' | 'fair' | 'moderate' | 'poor' | 'very_poor' | 'unknown';

export interface LatLon {
  lat: number;
  lon: number;
  label?: string | null;
}

export interface User {
  id: string;
  email: string;
  displayName: string;
  defaultMode: TravelMode;
  consentHistory: boolean;
  createdAt: string;
}

export type ProviderId = 'google' | 'github' | 'claude';
export interface AuthProvider { id: ProviderId; name: string }
export interface SignInMethods { password: boolean; providers: ProviderId[] }

export interface AuthResponse {
  accessToken: string;
  tokenType: 'Bearer';
  expiresIn: number;
  user: User;
}

export interface PointFeature<P> {
  type: 'Feature';
  geometry: { type: 'Point'; coordinates: [number, number] };
  properties: P;
}
export interface FeatureCollection<P> {
  type: 'FeatureCollection';
  dataUpdatedAt: string | null;
  features: PointFeature<P>[];
}

export interface BikeStation {
  stationId: string;
  name: string;
  capacity: number | null;
  bikesAvailable: number | null;
  ebikesAvailable: number | null;
  docksAvailable: number | null;
  isRenting: boolean | null;
  reportedAt: string | null;
  source: string;
}

export interface AqStation {
  stationId: string;
  name: string;
  municipality: string | null;
  stationType: string | null;
  measuredAt: string | null;
  no2: number | null;
  pm10: number | null;
  level: AqLevel;
  source: string;
}

export interface RouteAlternative {
  altIndex: number;
  geometry: { type: 'LineString'; coordinates: number[][] };
  distanceM: number;
  durationS: number;
  ascentM: number;
  descentM: number;
  exposure: { no2AvgUgm3: number | null; pm10AvgUgm3: number | null; index: number | null };
  co2SavedG: number;
  score: number;
  recommended: boolean;
}

export interface RoutePlan {
  planId: string;
  origin: LatLon;
  destination: LatLon;
  mode: TravelMode;
  priority: Priority;
  routingSource: 'ors' | 'osrm' | 'fallback';
  aqReferenceHour: string | null;
  expiresAt: string;
  alternatives: RouteAlternative[];
}

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface SavedRoute {
  id: string;
  name: string;
  mode: TravelMode;
  originLabel: string | null;
  origin: { lat: number; lon: number };
  destinationLabel: string | null;
  destination: { lat: number; lon: number };
  distanceM: number;
  durationS: number;
  ascentM: number;
  exposureIndex: number | null;
  co2SavedG: number;
  path?: { type: 'LineString'; coordinates: number[][] };
  createdAt: string;
}

export interface Trip {
  id: string;
  savedRouteId: string | null;
  mode: TravelMode;
  distanceM: number;
  exposureIndex: number | null;
  co2SavedG: number;
  travelledAt: string;
}

export interface Page<T> {
  total: number;
  items: T[];
}

export interface UserStats {
  period: string;
  trips: number;
  distanceKm: number;
  co2SavedKg: number;
  avgExposureIndex: number | null;
  byMode: Record<string, { trips: number; distanceKm: number }>;
}

export interface Dashboard {
  generatedAt: string;
  user: User | null;
  stats: UserStats | null;
  recentTrips: Trip[] | null;
  airQuality: {
    referenceHour: string | null;
    avgNo2: number | null;
    avgPm10: number | null;
    worstStation: { stationId: string; name: string; level: AqLevel } | null;
    source: string | null;
  } | null;
  bikes: { stationsOnline: number; bikesAvailable: number; ebikesAvailable: number; dataUpdatedAt: string | null } | null;
  degraded: string[];
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
}
export interface ChatResponse {
  reply: string;
  toolCalls: string[];
  routePlan: RoutePlan | null;
}

export type PoiCategory = 'museum' | 'monument' | 'culture' | 'religious' | 'bridge' | 'park' | 'square' | 'sport' | 'attraction';

export interface Poi {
  poiId: string;
  name: string;
  description: string | null;
  category: PoiCategory;
  imageUrl: string | null;
  wikipediaUrl: string | null;
  wikidataUrl: string | null;
  source: 'wikidata' | 'demo';
}

export interface RoutePoi extends Poi {
  lat: number;
  lon: number;
  distanceM: number;
  position: number;
}

export interface AqMeasurement {
  measuredAt: string;
  pollutant: 'NO2' | 'PM10' | 'PM2_5' | 'O3';
  valueUgm3: number;
  validated: boolean;
}

export interface AqGrid {
  pollutant: 'NO2' | 'PM10';
  referenceHour: string | null;
  cellSizeM: number;
  latStep: number;
  lonStep: number;
  stationsUsed: number;
  method: string;
  cells: { lat: number; lon: number; value: number; level: AqLevel }[];
}

// ---------------------------------------------------------------- semantic search
export interface PoiSearchHit extends Poi {
  lat: number;
  lon: number;
  score: number | null;
}
export interface PoiSearchResult {
  query: string;
  mode: 'semantic' | 'text';
  model: string | null;
  results: PoiSearchHit[];
}

// ---------------------------------------------------------------- real-time alerts (SSE)
export interface LiveStation {
  stationId: string;
  name: string;
  lon: number;
  lat: number;
  no2: number | null;
  pm10: number | null;
  level: AqLevel;
  measuredAt: string | null;
  source: string;
}
export interface AqSnapshot {
  referenceHour: string | null;
  sentAt: string;
  demo: boolean;
  stations: LiveStation[];
}
export interface RouteAlert {
  routeId: string;
  name: string;
  severity: 'warning' | 'danger';
  exposureIndex: number | null;
  reasons: ('exposure_above_who' | 'station_poor_nearby')[];
  stations: string[];
}

// ---------------------------------------------------------------- Voronoi zones
export interface AqZoneProps {
  stationId: string;
  name: string;
  pollutant: 'NO2' | 'PM10';
  value: number | null;
  level: AqLevel;
  measuredAt: string | null;
  areaKm2: number;
  source: string | null;
}
export interface AqZoneCollection {
  type: 'FeatureCollection';
  pollutant: 'NO2' | 'PM10';
  referenceHour: string | null;
  maxRadiusM: number;
  features: { type: 'Feature'; geometry: { type: 'Polygon'; coordinates: number[][][] }; properties: AqZoneProps }[];
}
