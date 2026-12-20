import * as Location from "expo-location";

export type Coords = { latitude: number; longitude: number; accuracy: number | null };
export class LocationDenied extends Error {}

/**
 * One reading of the device's position, asking for permission the first time.
 * `precise`: wait for GPS (check-in); otherwise a recent reading will do (sorting a list).
 */
export async function currentCoords({ precise }: { precise: boolean }): Promise<Coords> {
  const { status } = await Location.requestForegroundPermissionsAsync();
  if (status !== "granted") throw new LocationDenied("location permission denied");
  if (!precise) {
    const last = await Location.getLastKnownPositionAsync({ maxAge: 5 * 60_000 }).catch(() => null);
    if (last) return last.coords;
  }
  const position = await Location.getCurrentPositionAsync({
    accuracy: precise ? Location.Accuracy.High : Location.Accuracy.Balanced,
  });
  return position.coords;
}
