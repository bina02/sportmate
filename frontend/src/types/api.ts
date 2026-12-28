// Hand-written for now; to be generated from the API's OpenAPI schema.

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
/** The level a game is aimed at. ANY (レベル不問) is for games only, never a player's own level. */
export type GameLevel = "ANY" | SkillLevel;
/** From the birth date by Japanese school year; the server recomputes it every April. */
export type AgeGroup = "JUNIOR_HIGH" | "HIGH_SCHOOL" | "ADULT";

export type UserSport = { sport: string; skill_level: SkillLevel };

/** A picture shown with the self-introduction. */
export type ProfilePhoto = { id: number; url: string };

export type PublicProfile = {
  id: number;
  nickname: string;
  /** Unique ID, shown as @handle; friends search by it */
  handle: string;
  avatar_url: string | null;
  bio: string | null;
  home_area: string | null;
  age_group: AgeGroup;
  sports: UserSport[];
  photos: ProfilePhoto[];
};

export type FriendshipState = "NONE" | "REQUEST_SENT" | "REQUEST_RECEIVED" | "FRIENDS";

/** Another player's profile as the signed-in viewer sees it. */
export type UserProfile = PublicProfile & {
  friendship: FriendshipState;
  attendance: { attended: number; no_show: number; late_cancel: number; left_early: number; attendance_rate: number | null };
};

/** `email` is null for a LINE account that did not share one. */
export type MyProfile = PublicProfile & {
  email: string | null;
  birth_date: string;
  /** Verified a phone by SMS, or signed up / linked with LINE. */
  identity_verified: boolean;
  /** Must verify a phone before joining or hosting a game. */
  phone_verification_required: boolean;
  /** May review reports at /admin/reports. */
  is_admin: boolean;
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: MyProfile;
};


export type AuthProviderName = "google" | "line";

export type OAuthResult =
  | { result: "signed_in"; session: TokenResponse }
  | { result: "signup_required"; signup_token: string; email: string | null; nickname: string | null };

export type SocialSignupInput = {
  signup_token: string;
  nickname: string;
  handle: string;
  birth_date: string;
  home_area?: string | null;
};

export type LoginMethods = {
  has_password: boolean;
  identities: { provider: AuthProviderName; email: string | null; linked_at: string }[];
};

export type ProfileUpdate = Partial<Pick<MyProfile, "nickname" | "handle" | "bio" | "home_area">>;

export type Sport = {
  code: string;
  name: string;
  default_capacity: number;
  min_players: number;
  /** Shown as a button on the game form; the rest are found by search. */
  featured: boolean;
};

export type GameStatus = "OPEN" | "CONFIRMED" | "CANCELLED" | "FINISHED";
export type JoinPolicy = "FREE" | "APPROVAL";
/** PENDING: 人数が集まり次第予約. The host books once the game fills. */
export type BookingStatus = "BOOKED" | "NOT_NEEDED" | "PENDING";

export type CancelReason = "NOT_ENOUGH_PLAYERS" | "HOST_WITHDREW" | "HOST_CANCELLED" | "BOOKING_NOT_MADE";

export type GameSummary = {
  id: number;
  title: string;
  /** ひとこと: the host's one line about the game. */
  tagline: string | null;
  sport: { code: string; name: string };
  area: string | null;
  place_name: string;
  starts_at: string;
  ends_at: string;
  capacity: number;
  current_count: number;
  remaining: number;
  status: GameStatus;
  cancel_reason: CancelReason | null;
  /** The host's own words when they called the game off. */
  cancel_note: string | null;
  join_policy: JoinPolicy;
  skill_level: GameLevel;
  /** PENDING: the venue is not booked yet. */
  booking_status: BookingStatus;
  /** The host's own photo. null: the sport's preset picture (sportCover.ts). */
  cover_url: string | null;
  /** Metres from the position given to the search. null without one, or when the place has no coordinates. */
  distance_m?: number | null;
  /** Search only: the game is under way and its host is calling for this many more substitutes (急募). */
  urgent_seats?: number | null;
};

export type GameDetail = GameSummary & {
  host: { id: number; nickname: string };
  venue: Pick<Venue, "id" | "name" | "area" | "address" | "lat" | "lng" | "booking_url"> | null;
  location: { lat: string; lng: string; note: string | null } | null;
  min_players: number | null;
  court_no: string | null;
  fee_note: string | null;
  notes: string | null;
  created_at: string;
  /** Someone the signed-in viewer has blocked holds a seat in this game */
  blocked_user_joined: boolean;
  /** Whether players may bring guests (friends without an account) */
  allow_companions: boolean;
  /** Most people one application may bring in, the applicant included (at most half the roster) */
  max_group_size: number;
  /** Applications with guests wait for the host's answer, even in a FREE game */
  guests_need_approval: boolean;
};

/** A spot that is not a registered venue. The server works out its area from lat/lng. */
export type PinnedLocation = { lat: number; lng: number; note: string };

export type GameCreate = {
  title: string;
  sport: string;
  /** ひとこと: one line that sets the mood, at most 30 characters. */
  tagline?: string;
  /** Required with sport "other" (その他), the host's own name for it. */
  sport_name?: string;
  venue_id?: number;
  location?: PinnedLocation;
  starts_at: string;
  ends_at: string;
  capacity: number;
  min_players?: number;
  join_policy: JoinPolicy;
  /** Guests (friends without an account) each player may bring; 0 = none */
  max_guests: number;
  guests_need_approval: boolean;
  /** Friends without an account the host brings; they take seats at once */
  host_guests?: number;
  skill_level: GameLevel;
  booking_status: BookingStatus;
  court_no?: string;
  fee_note?: string;
  notes?: string;
};

export type ParticipationStatus = "PENDING" | "JOINED" | "WAITLISTED" | "REJECTED" | "CANCELLED";

export type Member = { id: number; nickname: string; avatar_url: string | null };
/** A search result; the handle tells apart people with the same nickname. */
export type FoundUser = Member & { handle: string };

export type Attendance = "ATTENDED" | "NO_SHOW" | "LATE_CANCEL" | "LEFT_EARLY" | "VOID";
export type LeaveReason = "INJURY" | "PERSONAL";
export type CheckIn = { checked_in_at: string; method: "GPS" | "QR" | "PEER" };
export type CheckInCode = { code: string; expires_at: string };

export type PlayerAttendance = {
  user: Member;
  checked_in: boolean;
  left_early: boolean;
  /** Why they left, as it stands now: the host's word once `leave_confirmed` */
  leave_reason: LeaveReason | null;
  leave_confirmed: boolean;
  /** Joined during the game from the host's call for players (急募) */
  is_substitute: boolean;
  /** The viewer is the host and may record that this player left */
  can_record_leave: boolean;
  /** Final result; null until it is decided */
  attendance: Attendance | null;
  /** What the viewer said about this player: true vouched, false disputed */
  my_answer: boolean | null;
  can_answer: boolean;
  /** Friends without an account the player brought */
  guest_count: number;
  /** The host reported that the guests did not come */
  guests_no_show: boolean;
};

export type AttendanceSheet = {
  check_in_opens_at: string;
  check_in_closes_at: string;
  review_closes_at: string;
  me: PlayerAttendance;
  players: PlayerAttendance[];
};

export type Message = {
  id: number;
  sender: Member;
  body: string;
  created_at: string;
  /** The viewer has blocked the sender; shown folded */
  sender_blocked: boolean;
};

export type Conversation = {
  id: number;
  type: "DM" | "GAME";
  /** The other person's nickname, or the game's title */
  title: string;
  other: (Member & { age_group: AgeGroup }) | null;
  game_id: number | null;
  game_status: GameStatus | null;
  /** Game chat only: picks the list thumbnail */
  sport: { code: string; name: string } | null;
  /** Game chat only: the host's photo. null: show the sport's preset picture */
  cover_url: string | null;
  last_message: { id: number; sender_id: number; body: string; created_at: string } | null;
  unread_count: number;
  can_send: boolean;
  /** Game chat only: the game has ended or was cancelled, so you may leave */
  can_leave: boolean;
};

export type NotificationKind =
  | "GAME_CONFIRMED"
  | "GAME_CANCELLED"
  | "SEAT_CONFIRMED"
  | "SEAT_OFFERED"
  | "SEAT_OFFER_EXPIRED"
  | "WAITLIST_SEAT_FREE"
  | "JOIN_REQUESTED"
  | "REQUEST_APPROVED"
  | "REQUEST_REJECTED"
  | "GUESTS_REQUESTED"
  | "GUESTS_APPROVED"
  | "GUESTS_REJECTED"
  | "ADDED_BY_FRIEND"
  | "COMPANION_DECLINED"
  | "REMOVED_BY_HOST"
  | "CHECK_IN_OPEN"
  | "NO_SHOW_RECORDED"
  | "PLAYER_LEFT_EARLY"
  | "LEFT_EARLY_RECORDED"
  | "URGENT_CALL"
  | "URGENT_CALL_ACCEPTED"
  | "BOOKING_NEEDED"
  | "BLOCKED_USER_JOINED"
  | "HOST_TRANSFER_REQUESTED"
  | "HOST_TRANSFER_ACCEPTED"
  | "HOST_TRANSFER_DECLINED"
  | "FRIEND_REQUEST"
  | "FRIEND_ACCEPTED"
  | "LOGIN_METHOD_ADDED"
  | "ACCOUNT_SANCTIONED";

export type AppNotification = {
  id: number;
  kind: NotificationKind;
  game_id: number | null;
  game_title: string | null;
  /** Details by kind, e.g. `expires_at` for SEAT_OFFERED, `nickname` for requests */
  data: Record<string, unknown>;
  created_at: string;
  read_at: string | null;
};

/** What the server pushes over the WebSocket. */
export type LiveEvent =
  | { type: "ready" }
  | { type: "notification"; notification: Pick<AppNotification, "id" | "kind" | "game_id" | "data" | "created_at"> }
  | { type: "message"; conversation_id: number; conversation_type: "DM" | "GAME"; game_id: number | null; message: Message };

export type HostTransfer = { from_user_id: number; to_user: Member; created_at: string };

export type FriendRequests = { incoming: Member[]; outgoing: Member[] };

export type Participation = {
  id: number;
  user: Member;
  status: ParticipationStatus;
  /** Friends without an account coming with this player ("+3") */
  guest_count: number;
  /** Set while the player asks the host to bring more guests: the number asked for */
  requested_guest_count: number | null;
  group_id: string | null;
  /** 1 = next in line; a group shares one position */
  waitlist_position: number | null;
  /** Set while a freed seat is being held for this waiting player */
  offer_expires_at: string | null;
  /** Set while a friend who was brought along has not said yes yet */
  confirm_by: string | null;
  /** Joined during the game from the host's call for players (急募) */
  is_substitute: boolean;
  /** Checked in, then left while the game was being played (途中離脱) */
  left_early: boolean;
  joined_at: string;
};

/** A game's call for substitutes while it is being played (急募), as the viewer sees it. */
export type UrgentCallState = {
  call: {
    id: number;
    status: "OPEN" | "FILLED" | "CLOSED";
    seats: number;
    filled: number;
    closes_at: string;
    created_at: string;
  } | null;
  is_open: boolean;
  seats_left: number;
  can_accept: boolean;
  /** Host only: players the game is short of right now */
  vacancies: number;
  /** Host only */
  can_open: boolean;
  calls_left: number;
};

export type Roster = {
  joined: Participation[];
  pending_count: number;
  waitlist_count: number;
  /** Host only: the first page (50) of `pending_count` */
  pending: Participation[] | null;
  /** Host only: the first page (50) of `waitlist_count`, in line order */
  waitlist: Participation[] | null;
  me: Participation | null;
  my_group: Participation[];
  /** Free seats are kept for the first group on the waitlist: a new application joins the line. */
  line_goes_first: boolean;
};

/** One of the player's own games at an overlapping time. */
export type OverlappingGame = { id: number; title: string; starts_at: string; ends_at: string };

/** The player's month in numbers, from the games they attended (Okinawa calendar). */
export type MonthRecord = {
  /** 1-12 */
  month: number;
  this_month: number;
  last_month: number;
  /** Weeks in a row with a game attended; this week counts once played */
  streak_weeks: number;
  /** The last 7 weeks, oldest first */
  recent_weeks: boolean[];
};

/** One of the signed-in player's games, with where they stand in it. */
export type MyGame = {
  game: GameSummary;
  is_host: boolean;
  status: ParticipationStatus;
  guest_count: number;
  waitlist_position: number | null;
  offer_expires_at: string | null;
  /** Set while the player was brought along and has not said yes yet */
  confirm_by: string | null;
  checked_in: boolean;
  attendance: Attendance | null;
  /** The player checked in, then left during the game */
  left_early: boolean;
  /** Requests waiting for the host's answer; 0 unless the player hosts */
  pending_count: number;
};

// --- Reports (docs/reports.md) ---

export type ReportReason = "HARASSMENT" | "SEXUAL" | "DANGEROUS_PLAY" | "SPAM" | "INAPPROPRIATE_PROFILE" | "OTHER";
export type SanctionKind = "HOLD" | "WARNING" | "SUSPENSION" | "BAN";

export type ReportInput = {
  user_id: number;
  reason: ReportReason;
  message_id?: number;
  game_id?: number;
  block: boolean;
};

/** Held, suspended or banned: no joining, hosting, messages or friend requests. */
export type Restriction = {
  restricted: boolean;
  kind: SanctionKind | null;
  ends_at: string | null;
  note: string | null;
};

export type CaseSummary = {
  user: Member;
  handle: string | null;
  open_reports: number;
  reporters: number;
  latest_at: string;
  reasons: ReportReason[];
  urgent: boolean;
  held: boolean;
};

export type ReportRecord = {
  id: number;
  reason: ReportReason;
  note: string | null;
  status: "OPEN" | "ACTIONED" | "DISMISSED";
  created_at: string;
  reporter: Member | null;
  profile_snapshot: { nickname?: string; bio?: string | null; avatar_url?: string | null };
  messages: { id: number; sender_id: number; sender_nickname: string; body: string; created_at: string; reported: boolean }[];
  game: { id: number; title: string; starts_at: string } | null;
  urgent: boolean;
};

export type Sanction = {
  id: number;
  kind: SanctionKind;
  created_at: string;
  ends_at: string | null;
  note: string | null;
  lifted_at: string | null;
  automatic: boolean;
};

export type ReportCase = {
  user: Member;
  handle: string | null;
  bio: string | null;
  joined_at: string;
  deleted: boolean;
  restriction: Restriction;
  sanctions: Sanction[];
  reports: ReportRecord[];
};

export type Decision = { action: "DISMISS" | "WARNING" | "BAN" } | { action: "SUSPENSION"; days: number };
