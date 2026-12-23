import type { ReactNode } from "react";
import { sportCover } from "../../sportCover";

type Props = {
  sport: { code: string; name: string };
  /** The game's id: picks which of the sport's preset photos it shows, the same one on every screen. */
  seed?: number;
  /** The host's own photo, shown in place of the sport's preset picture. */
  photo?: string | null;
  /** thumb: a small square; card: a big card; hero: the top of the game page */
  variant: "thumb" | "card" | "hero";
  children?: ReactNode;
  className?: string;
};

/**
 * A game's picture: the host's photo when they uploaded one, else the sport's preset photo,
 * else a colored cover with its name for sports without one.
 */
export function SportCover({ sport, seed, photo, variant, children, className }: Props) {
  const preset = sportCover(sport.code, sport.name, seed);
  const c = photo ? { ...preset, photo } : preset;
  const cls = `cover cover-${variant}${c.photo ? "" : " drawn"}${className ? ` ${className}` : ""}`;
  return (
    <div className={cls} style={{ backgroundImage: c.photo ? `url(${c.photo})` : c.gradient }} aria-hidden={!children}>
      {!c.photo && (
        <>
          <span className="cover-emoji">{c.emoji}</span>
          {variant !== "thumb" && <span className="cover-name">{c.label}</span>}
        </>
      )}
      {children}
    </div>
  );
}
