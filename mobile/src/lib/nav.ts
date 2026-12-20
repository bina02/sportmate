import { router, type Href } from "expo-router";

/** Open a screen by its path, the same paths as the web app ("/games/12", "/users/3"). */
export const go = (path: string) => router.push(path as Href);
/** Open a screen in place of this one. */
export const goReplace = (path: string) => router.replace(path as Href);
