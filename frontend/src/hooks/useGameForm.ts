import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate } from "react-router";
import { createGame } from "../api/games";
import { listMyFriends } from "../api/users";
import { searchVenues } from "../api/venues";
import type { PlacePick } from "../components/place/PlacePicker";
import { toGameTimes } from "../time";
import type { BookingStatus, GameCreate, JoinPolicy, SkillLevel, Sport } from "../types/api";
import { gameKey } from "./useGameDetail";
import { OTHER_SPORT } from "./useReferenceData";
import { myGamesKey } from "./useMyGames";

export type PlaceMode = "venue" | "pin";

export type GameDraft = {
  title: string;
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
  /** Whether players may apply with friends (each group up to half the roster). */
  allowCompanions: boolean;
  skillLevel: SkillLevel;
  bookingStatus: BookingStatus;
  courtNo: string;
  feeNote: string;
  notes: string;
  /** Friends already coming with the host, seated when the game is posted. */
  memberIds: number[];
};

const EMPTY: GameDraft = {
  title: "",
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
  allowCompanions: true,
  skillLevel: "BEGINNER",
  bookingStatus: "BOOKED",
  courtNo: "",
  feeNote: "",
  notes: "",
  memberIds: [],
};

function toRequest(d: GameDraft): GameCreate {
  const optional = (value: string) => value.trim() || undefined;
  return {
    title: d.title,
    sport: d.sport,
    sport_name: d.sport === OTHER_SPORT ? d.sportName.trim() : undefined,
    ...(d.placeMode === "venue"
      ? { venue_id: Number(d.venueId) }
      : { location: { lat: Number(d.pin.lat), lng: Number(d.pin.lng), note: d.pin.note, area: d.pin.area } }),
    ...toGameTimes(d.date, d.startTime, d.endTime),
    capacity: Number(d.capacity),
    min_players: d.minPlayers ? Number(d.minPlayers) : undefined,
    join_policy: d.joinPolicy,
    allow_companions: d.allowCompanions,
    skill_level: d.skillLevel,
    booking_status: d.bookingStatus,
    court_no: optional(d.courtNo),
    fee_note: optional(d.feeNote),
    notes: optional(d.notes),
    member_ids: d.memberIds,
  };
}

export function useGameForm(sports: Sport[]) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<GameDraft>(EMPTY);

  // Venues that list the chosen sport; any venue for a sport outside the list.
  const venues = useQuery({
    queryKey: ["venues", draft.sport],
    queryFn: () => searchVenues(draft.sport === OTHER_SPORT ? {} : { sport: draft.sport }),
    enabled: draft.sport !== "",
  });

  const friends = useQuery({ queryKey: ["friends"], queryFn: listMyFriends });

  const save = useMutation({
    mutationFn: (d: GameDraft) => createGame(toRequest(d)),
    onSuccess: (game) => {
      queryClient.setQueryData(gameKey(game.id), game);
      queryClient.invalidateQueries({ queryKey: ["games"] });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      navigate(`/games/${game.id}`, { replace: true, state: { created: true } });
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

  // The host and their friends leave at least one seat open.
  const maxMembers = Math.max(0, (Number(draft.capacity) || 0) - 2);
  const toggleMember = (id: number) =>
    update({
      memberIds: draft.memberIds.includes(id)
        ? draft.memberIds.filter((x) => x !== id)
        : draft.memberIds.length < maxMembers
          ? [...draft.memberIds, id]
          : draft.memberIds,
    });

  // The place name the map last filled in, replaced by the next pick unless the host edited it.
  const pickedName = useRef("");
  const pickPlace = ({ lat, lng, name, area }: PlacePick) => {
    save.reset();
    setDraft((d) => {
      const noteIsOurs = d.pin.note === "" || d.pin.note === pickedName.current;
      const note = name && noteIsOurs ? name : d.pin.note;
      if (name && noteIsOurs) pickedName.current = name;
      return { ...d, pin: { lat: lat.toFixed(6), lng: lng.toFixed(6), note, area: area ?? d.pin.area } };
    });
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
    friends: friends.data ?? [],
    maxMembers,
    toggleMember,
    pickPlace,
    pinCurrentPosition,
    locating,
    submit: (onError?: (error: Error) => void) => save.mutate(draft, { onError }),
    saving: save,
  };
}
