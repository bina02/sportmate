// The picture behind a game: a photo for sports we have one for, otherwise a
// colored cover drawn from the sport's name (custom sports have no photo).
// Photo credits: assets/sports/CREDITS.md

const PHOTOS: Record<string, string> = {
  soccer: "soccer",
  futsal: "futsal",
  basketball: "basketball",
  basketball_3x3: "basketball",
  volleyball: "volleyball",
  badminton: "badminton",
  tennis: "tennis",
  soft_tennis: "tennis",
  table_tennis: "tabletennis",
  baseball: "baseball",
  softball: "softball",
  pickleball: "pickleball",
  handball: "handball",
  rugby: "rugby",
  ultimate: "frisbee",
  golf: "golf",
  bowling: "bowling",
  running: "running",
  cycling: "cycling",
  hiking: "hiking",
  swimming: "swimming",
  surfing: "surfing",
  bouldering: "bouldering",
  yoga: "yoga",
  american_football: "americanfootball",
  sup: "sup",
  kayak: "kayak",
  diving: "diving",
  fitness: "fitness",
  boxing: "boxing",
  karate: "karate",
  dance: "dance",
  skateboard: "skateboard",
  beach_volleyball: "beachvolleyball",
  beach_soccer: "beachsoccer",
  squash: "squash",
  lacrosse: "lacrosse",
  dodgeball: "dodgeball",
};

const EMOJI: Record<string, string> = {
  soccer: "⚽", futsal: "🥅", beach_soccer: "🏖️", basketball: "🏀", basketball_3x3: "⛹️",
  volleyball: "🏐", beach_volleyball: "🌴", badminton: "🏸", tennis: "🎾", soft_tennis: "⚪",
  table_tennis: "🏓", pickleball: "🥒", squash: "🧱", baseball: "⚾", softball: "🥎",
  handball: "🤾", rugby: "🏉", lacrosse: "🥍", ultimate: "🥏", dodgeball: "🔴", golf: "⛳",
  bowling: "🎳", running: "🏃", cycling: "🚴", hiking: "🥾", swimming: "🏊", surfing: "🏄",
  bouldering: "🧗", yoga: "🧘", american_football: "🏈", sup: "🚣", kayak: "🛶", diving: "🤿",
  fitness: "🏋️", boxing: "🥊", karate: "🥋", dance: "💃", skateboard: "🛹", free: "🙌",
};

const GRADIENTS: [string, string][] = [
  ["#ff8a3d", "#d9381e"],
  ["#7b5cff", "#2b1a9e"],
  ["#14c38e", "#0a6b5a"],
  ["#2ab3ff", "#1546c9"],
  ["#ff5fa2", "#b0186a"],
  ["#f5b82e", "#b8650a"],
];

/** The emoji shown for a sport on buttons and drawn covers. */
export const sportEmoji = (code: string) => EMOJI[code] ?? "✨";

function hash(s: string) {
  let h = 0;
  for (const ch of s) h = (h * 31 + ch.codePointAt(0)!) | 0;
  return Math.abs(h);
}

/** photo: the name of a bundled picture (ui/sportPhotos.ts); gradient: two colours, top-left to bottom-right. */
export type Cover = { photo: string | null; gradient: [string, string]; emoji: string; label: string };

/** `name` is what the game shows as its sport: for その他 it is the host's own name for it. */
export function sportCover(code: string, name: string): Cover {
  const file = PHOTOS[code];
  // The same sport name always gets the same color.
  const [a, b] = GRADIENTS[hash(name) % GRADIENTS.length];
  return {
    photo: file ?? null,
    gradient: [a, b],
    emoji: EMOJI[code] ?? "✨",
    label: name,
  };
}
