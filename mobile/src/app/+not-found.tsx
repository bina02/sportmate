import { Redirect } from "expo-router";

/** An unknown link goes home, as on the web. */
export default function NotFound() {
  return <Redirect href="/" />;
}
