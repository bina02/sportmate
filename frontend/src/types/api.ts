// Hand-written for now; to be generated from the API's OpenAPI schema.
export type Health = { status: "ok" | "degraded"; database: boolean; redis: boolean };

export type Venue = {
  id: number;
  name: string;
  area: string | null;
  venue_type: string | null;
  address: string | null;
  lat: string | null;
  lng: string | null;
  check_in_radius: number;
  court_count: number;
  sports: string[];
  booking_url: string | null;
  verified: boolean;
};
