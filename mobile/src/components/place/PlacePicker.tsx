import * as Location from "expo-location";
import { useEffect, useRef, useState } from "react";
import { Platform, StyleSheet, View } from "react-native";
import MapView, { Marker, PROVIDER_GOOGLE, type LatLng as MapLatLng } from "react-native-maps";
import { isInOkinawa, NAHA } from "../../lib/okinawa";
import { Alert, Btn2, Input, Row, T } from "../../ui/kit";
import { C, R } from "../../ui/theme";

export type LatLng = { lat: number; lng: number };

/** A spot the host picked. `name` and `area` are filled in when the map knows them. */
export type PlacePick = LatLng & { name?: string; area?: string };

type Props = {
  value: LatLng | null;
  /** Okinawa's municipalities; a picked place's town is matched against these. */
  areas: string[];
  onPick: (pick: PlacePick) => void;
  onUseCurrentPosition: () => void;
  locating: boolean;
};

const toMap = (p: LatLng): MapLatLng => ({ latitude: p.lat, longitude: p.lng });
const region = (p: LatLng, zoomedIn: boolean) => ({ ...toMap(p), latitudeDelta: zoomedIn ? 0.006 : 0.6, longitudeDelta: zoomedIn ? 0.006 : 0.6 });
// Google on Android (Apple Maps is the native map on iPhone).
const provider = Platform.OS === "android" ? PROVIDER_GOOGLE : undefined;

/** The municipality of a spot, from the device's reverse geocoder. */
async function areaAt(at: LatLng, areas: string[]): Promise<string | undefined> {
  const found = await Location.reverseGeocodeAsync({ latitude: at.lat, longitude: at.lng }).catch(() => []);
  return matchArea(
    found.flatMap((a) => [a.city, a.district, a.subregion, a.region]),
    areas,
  );
}

/**
 * Pick a free spot (a park court, a beach) by searching or tapping the map.
 * Hosts never see coordinates: the pin is the input.
 */
export function PlacePicker({ value, areas, onPick, onUseCurrentPosition, locating }: Props) {
  const map = useRef<MapView>(null);
  const [outside, setOutside] = useState(false);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [notFound, setNotFound] = useState(false);

  // Bring the pin into view when it moves from outside the map (search, current position).
  useEffect(() => {
    if (value) map.current?.animateToRegion(region(value, true), 300);
  }, [value?.lat, value?.lng]); // eslint-disable-line react-hooks/exhaustive-deps

  const pinAt = async (at: LatLng, name?: string) => {
    if (!isInOkinawa(at)) {
      setOutside(true);
      return;
    }
    setOutside(false);
    onPick({ ...at, name });
    const area = await areaAt(at, areas);
    if (area) onPick({ ...at, name, area });
  };

  const search = async () => {
    const q = query.trim();
    if (!q) return;
    setSearching(true);
    setNotFound(false);
    try {
      // Okinawa first: the same name is common across Japan.
      const found = await Location.geocodeAsync(q.includes("沖縄") ? q : `沖縄県 ${q}`);
      const hit = found.map((f) => ({ lat: f.latitude, lng: f.longitude })).find(isInOkinawa);
      if (hit) await pinAt(hit, q);
      else setNotFound(true);
    } catch {
      setNotFound(true);
    } finally {
      setSearching(false);
    }
  };

  return (
    <View style={{ gap: 8 }}>
      <Row>
        <Input style={{ flex: 1 }} placeholder="公園・ビーチ名で検索" value={query} onChangeText={setQuery} returnKeyType="search" onSubmitEditing={search} />
        <Btn2 title={searching ? "検索中…" : "検索"} disabled={searching} onPress={search} />
      </Row>
      <View style={s.map}>
        <MapView
          ref={map}
          provider={provider}
          style={StyleSheet.absoluteFill}
          initialRegion={region(value ?? NAHA, !!value)}
          userInterfaceStyle="dark"
          toolbarEnabled={false}
          onPress={(e) => pinAt({ lat: e.nativeEvent.coordinate.latitude, lng: e.nativeEvent.coordinate.longitude })}
          onPoiClick={(e) => pinAt({ lat: e.nativeEvent.coordinate.latitude, lng: e.nativeEvent.coordinate.longitude }, e.nativeEvent.name.split("\n")[0])}
        >
          {value && (
            <Marker
              coordinate={toMap(value)}
              draggable
              onDragEnd={(e) => pinAt({ lat: e.nativeEvent.coordinate.latitude, lng: e.nativeEvent.coordinate.longitude })}
            />
          )}
        </MapView>
      </View>
      {outside && <Alert>沖縄県内の場所を選んでください。</Alert>}
      {notFound && <Alert tone="info">見つかりませんでした。地図をタップしてピンを置いてください。</Alert>}
      <Row>
        <T style={{ flex: 1, fontSize: 12, color: value ? C.primaryStrong : C.muted }}>
          {value ? "📍 ピンを置きました。長押しでドラッグして微調整できます" : "検索するか、地図をタップしてピンを置いてください"}
        </T>
        <Btn2 small title={locating ? "取得中…" : "現在地"} disabled={locating} onPress={onUseCurrentPosition} />
      </Row>
    </View>
  );
}

/** Where a game is played, on a small read-only map. */
export function VenueMap({ at, name }: { at: LatLng; name: string }) {
  return (
    <View style={s.map} accessibilityLabel={`${name}の地図`}>
      <MapView
        provider={provider}
        style={StyleSheet.absoluteFill}
        region={region(at, true)}
        userInterfaceStyle="dark"
        scrollEnabled={false}
        zoomEnabled={false}
        rotateEnabled={false}
        pitchEnabled={false}
        toolbarEnabled={false}
      >
        <Marker coordinate={toMap(at)} title={name} />
      </MapView>
    </View>
  );
}

/** The first address part that is one of Okinawa's municipalities, e.g. 北谷町. */
export function matchArea(parts: (string | null | undefined)[] | undefined, areas: string[]) {
  return parts?.find((p): p is string => !!p && areas.includes(p));
}


const s = StyleSheet.create({
  map: { height: 240, borderRadius: R.control, overflow: "hidden", borderWidth: 1, borderColor: C.line, backgroundColor: C.surfaceSoft },
});
