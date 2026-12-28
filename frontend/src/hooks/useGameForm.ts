import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { createGame, uploadCover } from "../api/games";
import { areaAt } from "../api/reference";
import { searchVenues } from "../api/venues";
import type { PlacePick } from "../components/place/PlacePicker";
import { prepareImage } from "../photoUpload";
import { toGameTimes } from "../time";
import type { BookingStatus, GameCreate, GameLevel, JoinPolicy, Sport } from "../types/api";
import { gameKey } from "./useGameDetail";
import { FREE_SPORT, OTHER_SPORT } from "./useReferenceData";
import { myGamesKey } from "./useMyGames";

export type PlaceMode = "venue" | "pin";

/** Finding the town a pin is in: asked of the server each time the pin moves. */
export type AreaLookup = "checking" | "found" | "none" | "failed";

/** A cover photo chosen on the form, uploaded once the game is posted. */
export type CoverChoice = { blob: Blob; name: string; preview: string };

/** Longest ひとこと the server takes. */
export const TAGLINE_MAX = 30;

export type GameDraft = {
  title: string;
  /** ひとこと: one line about the mood, shown under the title on lists. */
  tagline: string;
  sport: string;
  /** The sport's name when sport is その他. */
  sportName: string;
  placeMode: PlaceMode;
  venueId: string;
  pin: { lat: string; lng: string; note: string; area: string };
  date: string;
  startTime: string;
  endTime: string;
  capacity: string;
  minPlayers: string;
  joinPolicy: JoinPolicy;
  /** Guests (friends without an account) per player; 0 = not allowed. */
  maxGuests: number;
  guestsNeedApproval: boolean;
  /** Guests the host brings themselves; they take seats when the game is posted. */
  hostGuests: number;
  skillLevel: GameLevel;
  bookingStatus: BookingStatus;
  courtNo: string;
  feeNote: string;
  notes: string;
};

const EMPTY: GameDraft = {
  title: "",
  tagline: "",
  sport: "",
  sportName: "",
  placeMode: "venue",
  venueId: "",
  pin: { lat: "", lng: "", note: "", area: "" },
  date: "",
  startTime: "19:00",
  endTime: "21:00",
  capacity: "",
  minPlayers: "",
  joinPolicy: "FREE",
  maxGuests: 0,
  // On unless the host turns it off: nobody brings friends unasked.
  guestsNeedApproval: true,
  hostGuests: 0,
  skillLevel: "ANY",
  bookingStatus: "BOOKED",
  courtNo: "",
  feeNote: "",
  notes: "",
};

function toRequest(d: GameDraft): GameCreate {
  const optional = (value: string) => value.trim() || undefined;
  return {
    title: d.title,
    tagline: optional(d.tagline),
    sport: d.sport,
    sport_name: d.sport === OTHER_SPORT ? d.sportName.trim() : undefined,
    ...(d.placeMode === "venue"
      ? { venue_id: Number(d.venueId) }
      : { location: { lat: Number(d.pin.lat), lng: Number(d.pin.lng), note: d.pin.note } }),
    ...toGameTimes(d.date, d.startTime, d.endTime),
    capacity: Number(d.capacity),
    min_players: d.minPlayers ? Number(d.minPlayers) : undefined,
    join_policy: d.joinPolicy,
    // The server also caps it at what the capacity allows.
    max_guests: d.maxGuests,
    // Only matters where players are otherwise seated at once.
    guests_need_approval: d.joinPolicy === "FREE" && d.guestsNeedApproval,
    host_guests: Math.min(d.hostGuests, Math.max(0, Number(d.capacity) - 1)),
    skill_level: d.skillLevel,
    booking_status: d.bookingStatus,
    court_no: optional(d.courtNo),
    fee_note: optional(d.feeNote),
    notes: optional(d.notes),
  };
}

/** `initial` fills in some fields up front (the practice starts on tomorrow's date). */
export function useGameForm(sports: Sport[], initial?: Partial<GameDraft>) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<GameDraft>(() => ({ ...EMPTY, ...initial }));

  // Venues that list the chosen sport; any venue for a sport outside the list.
  const venues = useQuery({
    queryKey: ["venues", draft.sport],
    queryFn: () => searchVenues(draft.sport === OTHER_SPORT || draft.sport === FREE_SPORT ? {} : { sport: draft.sport }),
    enabled: draft.sport !== "",
  });

  // No photo chosen: the game shows its sport's preset picture.
  const [cover, setCover] = useState<CoverChoice | null>(null);
  useEffect(() => () => { if (cover) URL.revokeObjectURL(cover.preview); }, [cover]);
  const coverPicking = useMutation({
    // Checks the type and shrinks a large phone photo, like the profile pictures.
    mutationFn: prepareImage,
    onSuccess: ({ blob, name }) => setCover({ blob, name, preview: URL.createObjectURL(blob) }),
  });

  const save = useMutation({
    mutationFn: async (d: GameDraft) => {
      const game = await createGame(toRequest(d));
      if (!cover) return { game, coverFailed: false };
      // The game is posted either way: a failed photo only leaves the preset picture,
      // which the host can change from the game page.
      return uploadCover(game.id, cover.blob, cover.name).then(
        (withCover) => ({ game: withCover, coverFailed: false }),
        () => ({ game, coverFailed: true }),
      );
    },
    onSuccess: ({ game, coverFailed }) => {
      queryClient.setQueryData(gameKey(game.id), game);
      queryClient.invalidateQueries({ queryKey: ["games"] });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      navigate(`/games/${game.id}`, { replace: true, state: { created: true, coverFailed } });
    },
  });

  const update = (changes: Partial<GameDraft>) => {
    save.reset();
    setDraft((d) => ({ ...d, ...changes }));
  };

  // A new sport fills in its usual roster size and clears a venue that may not offer it.
  const setSport = (code: string, sportName = "") => {
    const sport = sports.find((s) => s.code === code);
    update({ sport: code, sportName, venueId: "", capacity: sport ? String(sport.default_capacity) : "", minPlayers: "" });
  };

  const sportMinimum = sports.find((s) => s.code === draft.sport)?.min_players;

  // The place name the map last filled in, replaced by the next pick unless the host edited it.
  const pickedName = useRef("");
  const pickPlace = ({ lat, lng, name }: PlacePick) => {
    save.reset();
    setDraft((d) => {
      const noteIsOurs = d.pin.note === "" || d.pin.note === pickedName.current;
      const note = name && noteIsOurs ? name : d.pin.note;
      if (name && noteIsOurs) pickedName.current = name;
      // The old pin's town never stays behind: it is empty until the new one is known.
      return { ...d, pin: { lat: lat.toFixed(6), lng: lng.toFixed(6), note, area: "" } };
    });
    void findArea(lat, lng);
  };

  // The area comes from where the pin is, the same way the server decides it when the
  // game is posted. Only the latest pin's answer is kept.
  const [areaLookup, setAreaLookup] = useState<AreaLookup | null>(null);
  const lookupId = useRef(0);
  const findArea = async (lat: number, lng: number) => {
    const id = ++lookupId.current;
    setAreaLookup("checking");
    try {
      const { area } = await areaAt(lat, lng);
      if (id !== lookupId.current) return;
      setDraft((d) => ({ ...d, pin: { ...d.pin, area: area ?? "" } }));
      setAreaLookup(area ? "found" : "none");
    } catch {
      if (id === lookupId.current) setAreaLookup("failed");
    }
  };

  // Pin the spot where the host is standing.
  const [locating, setLocating] = useState(false);
  const pinCurrentPosition = () => {
    if (!navigator.geolocation) return;
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        pickPlace({ lat: coords.latitude, lng: coords.longitude });
      },
      () => setLocating(false),
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  return {
    draft,
    update,
    setSport,
    venues: venues.data ?? [],
    sportMinimum,
    pickPlace,
    pinCurrentPosition,
    areaLookup,
    retryArea: () => void findArea(Number(draft.pin.lat), Number(draft.pin.lng)),
    locating,
    cover,
    chooseCover: (file: File) => coverPicking.mutate(file),
    clearCover: () => {
      coverPicking.reset();
      setCover(null);
    },
    coverPicking,
    submit: (onError?: (error: Error) => void) => save.mutate(draft, { onError }),
    saving: save,
  };
}
