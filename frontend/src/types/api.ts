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

export type SkillLevel = "BEGINNER" | "INTERMEDIATE" | "ADVANCED";
export type StudentType = "NONE" | "JUNIOR_HIGH" | "HIGH_SCHOOL" | "UNIVERSITY";

export type UserSport = { sport: string; skill_level: SkillLevel };

export type PublicProfile = {
  id: number;
  nickname: string;
  avatar_url: string | null;
  bio: string | null;
  home_area: string | null;
  student_type: StudentType;
  sports: UserSport[];
};

export type MyProfile = PublicProfile & { email: string; birth_date: string };

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: MyProfile;
};

export type SignupInput = {
  email: string;
  password: string;
  nickname: string;
  birth_date: string;
  student_type?: StudentType;
  home_area?: string | null;
};

export type ProfileUpdate = Partial<Pick<MyProfile, "nickname" | "avatar_url" | "bio" | "home_area" | "student_type">>;

export type Sport = { code: string; name: string; default_capacity: number; min_players: number };
