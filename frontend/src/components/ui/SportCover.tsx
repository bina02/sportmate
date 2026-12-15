import type { ReactNode } from "react";
import { sportCover } from "../../sportCover";

type Props = {
  sport: { code: string; name: string };
  /** thumb: a small square; card: a big card; hero: the top of the game page */
  variant: "thumb" | "card" | "hero";
  children?: ReactNode;
  className?: string;
};

/** A game's picture: the sport's photo, or a colored cover with its name for sports without one. */
export function SportCover({ sport, variant, children, className }: Props) {
  const c = sportCover(sport.code, sport.name);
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
