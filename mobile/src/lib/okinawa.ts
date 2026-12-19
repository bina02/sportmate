/** The same box the API accepts for a game's location (backend app/domain/areas.py). */
export const OKINAWA_BOUNDS = { south: 24, west: 122.9, north: 28, east: 131.4 };

export const NAHA = { lat: 26.2124, lng: 127.6809 };

export function isInOkinawa({ lat, lng }: { lat: number; lng: number }) {
  return lat >= OKINAWA_BOUNDS.south && lat <= OKINAWA_BOUNDS.north && lng >= OKINAWA_BOUNDS.west && lng <= OKINAWA_BOUNDS.east;
}
