import { AdvancedMarker, APIProvider, Map, useMap, useMapsLibrary, type MapMouseEvent } from "@vis.gl/react-google-maps";
import { useEffect, useRef, useState } from "react";
import { GOOGLE_MAPS_API_KEY, GOOGLE_MAPS_MAP_ID, isInOkinawa, NAHA, OKINAWA_BOUNDS } from "./okinawa";

export type LatLng = { lat: number; lng: number };

/**
 * A spot the host picked. `name` is filled in when the map knows it (a landmark or a
 * search result). The area is not: the server works it out from the coordinates.
 */
export type PlacePick = LatLng & { name?: string };

type Props = {
  value: LatLng | null;
  onPick: (pick: PlacePick) => void;
  /** Falls back to the device's position when the map can't be shown. */
  onUseCurrentPosition: () => void;
  locating: boolean;
};

/**
 * Pick a free spot (a park court, a beach) by searching or tapping a Google map.
 * Hosts never see coordinates: the pin is the input.
 */
export function PlacePicker(props: Props) {
  if (!GOOGLE_MAPS_API_KEY) return <NoMapFallback {...props} />;
  return (
    <APIProvider apiKey={GOOGLE_MAPS_API_KEY} language="ja" region="JP">
      <MapPicker {...props} />
    </APIProvider>
  );
}

function MapPicker({ value, onPick, onUseCurrentPosition, locating }: Props) {
  const map = useMap();
  const places = useMapsLibrary("places");
  const [outside, setOutside] = useState(false);

  // Bring the pin into view when it moves from outside the map (search, current position).
  useEffect(() => {
    if (map && value) map.panTo(value);
  }, [map, value]);

  const pick = (p: PlacePick) => {
    if (!isInOkinawa(p)) {
      setOutside(true);
      return;
    }
    setOutside(false);
    onPick(p);
  };

  // A tapped landmark also gives its name.
  const pinAt = async (at: LatLng, placeId?: string | null) => {
    if (placeId && places) {
      const place = new places.Place({ id: placeId });
      await place.fetchFields({ fields: ["displayName"] }).catch(() => null);
      pick({ ...at, name: place.displayName ?? undefined });
      return;
    }
    pick(at);
  };

  return (
    <div className="place-picker">
      <PlaceSearch onPick={pick} />
      <div className="place-map">
        <Map
          defaultCenter={value ?? NAHA}
          defaultZoom={value ? 16 : 10}
          mapId={GOOGLE_MAPS_MAP_ID}
          disableDefaultUI
          zoomControl
          clickableIcons
          onClick={(e: MapMouseEvent) => {
            e.stop(); // keep Google's own info window closed; the pin is the feedback
            if (e.detail.latLng) void pinAt(e.detail.latLng, e.detail.placeId);
          }}
        >
          {value && (
            <AdvancedMarker
              position={value}
              draggable
              onDragEnd={(e) => {
                const at = e.latLng?.toJSON();
                if (at) void pinAt(at);
              }}
            />
          )}
        </Map>
      </div>
      {outside && (
        <p className="alert error" role="alert">
          沖縄県内の場所を選んでください。
        </p>
      )}
      <div className="row place-picker-foot">
        <span className={value ? "place-status set" : "place-status"}>
          {value ? "📍 ピンを置きました。ドラッグで微調整できます" : "検索するか、地図をタップしてピンを置いてください"}
        </span>
        <button type="button" className="btn2 small" disabled={locating} onClick={onUseCurrentPosition}>
          {locating ? "取得中…" : "現在地"}
        </button>
      </div>
    </div>
  );
}

/**
 * Where a game is played (a registered venue, or the host's pin), on the same
 * map the pin picker uses. Read-only: the map only shows the spot.
 */
export function VenueMap({ at, name }: { at: LatLng; name: string }) {
  if (!GOOGLE_MAPS_API_KEY) return null;
  return (
    <APIProvider apiKey={GOOGLE_MAPS_API_KEY} language="ja" region="JP">
      <div className="place-map" role="group" aria-label={`${name}の地図`}>
        <Map defaultCenter={at} defaultZoom={16} mapId={GOOGLE_MAPS_MAP_ID} disableDefaultUI zoomControl clickableIcons={false}>
          <VenueMarker at={at} name={name} />
        </Map>
      </div>
    </APIProvider>
  );
}

function VenueMarker({ at, name }: { at: LatLng; name: string }) {
  const map = useMap();
  // Follow the select: choosing another venue moves the map to it.
  useEffect(() => {
    map?.panTo(at);
  }, [map, at.lat, at.lng]);
  return <AdvancedMarker position={at} title={name} />;
}

/** Google's place search box, limited to Okinawa. */
function PlaceSearch({ onPick }: { onPick: (p: PlacePick) => void }) {
  const places = useMapsLibrary("places");
  const box = useRef<HTMLDivElement>(null);
  // The handler changes on every render; the element is created once.
  const latest = useRef(onPick);
  latest.current = onPick;

  useEffect(() => {
    if (!places || !box.current) return;
    const input = new places.PlaceAutocompleteElement({
      includedRegionCodes: ["jp"],
      locationRestriction: OKINAWA_BOUNDS,
    });
    input.placeholder = "公園・ビーチ名で検索";
    const onSelect = async (event: Event) => {
      const place = (event as google.maps.places.PlacePredictionSelectEvent).placePrediction.toPlace();
      await place.fetchFields({ fields: ["displayName", "location"] });
      const at = place.location?.toJSON();
      if (!at) return;
      latest.current({ ...at, name: place.displayName ?? undefined });
    };
    input.addEventListener("gmp-select", onSelect);
    box.current.append(input);
    return () => {
      input.removeEventListener("gmp-select", onSelect);
      input.remove();
    };
  }, [places]);

  return <div ref={box} className="place-search" />;
}

/** Without a Maps API key (a fresh local checkout) the host can still pin where they stand. */
function NoMapFallback({ value, onUseCurrentPosition, locating }: Props) {
  return (
    <div className="place-picker">
      <p className="alert info">地図を表示できません(Google Maps の API キーが未設定です)。会場にいる場合は現在地で指定できます。</p>
      <button type="button" className="btn2" disabled={locating} onClick={onUseCurrentPosition}>
        {locating ? "現在地を取得中…" : value ? "📍 現在地を設定済み・取り直す" : "現在地を使う"}
      </button>
    </div>
  );
}
