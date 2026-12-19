import { useState } from "react";
import { OTHER_SPORT } from "../../hooks/useReferenceData";
import { sportEmoji } from "../../sportCover";
import type { Sport } from "../../types/api";

type Props = {
  sports: Sport[];
  /** Sport code, "" before one is chosen. */
  value: string;
  /** The host's own name when value is "other". */
  customName: string;
  onSelect: (code: string, customName?: string) => void;
};

/** Hiragana to katakana, so "ぴっく" finds ピックルボール. */
export const normalize = (s: string) =>
  s
    .trim()
    .toLowerCase()
    .replace(/[ぁ-ゖ]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0x60));

/**
 * The popular sports as buttons; その他 opens a search over every sport, and a sport
 * that is not listed can be typed in as is.
 */
export function SportPicker({ sports, value, customName, onSelect }: Props) {
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState("");

  const featured = sports.filter((s) => s.featured);
  const listed = sports.filter((s) => s.code !== OTHER_SPORT);
  const chosen = sports.find((s) => s.code === value);
  // A sport picked from the search, shown as its own selected button.
  const searchedLabel = value === OTHER_SPORT ? customName : chosen && !chosen.featured ? chosen.name : "";

  const q = normalize(query);
  const matches = q ? listed.filter((s) => normalize(s.name).includes(q) || s.code.includes(q)) : listed;
  const exact = listed.some((s) => normalize(s.name) === q);

  const choose = (code: string, name?: string) => {
    onSelect(code, name);
    setSearching(false);
    setQuery("");
  };

  return (
    <div className="stack tight">
      <div className="sport-tiles">
        {featured.map((s) => (
          <button type="button" key={s.code} className="sport-tile" aria-pressed={value === s.code} onClick={() => choose(s.code)}>
            <span className="tile-emoji">{sportEmoji(s.code)}</span>
            <span className={tileNameClass(s.name)}>{s.name}</span>
          </button>
        ))}
        {searchedLabel && (
          <button type="button" className="sport-tile" aria-pressed="true" onClick={() => setSearching(true)}>
            <span className="tile-emoji">{sportEmoji(value)}</span>
            <span className={tileNameClass(searchedLabel)}>{searchedLabel}</span>
          </button>
        )}
        <button type="button" className="sport-tile" aria-pressed={searching} aria-expanded={searching} onClick={() => setSearching(!searching)}>
          <span className="tile-emoji">＋</span>
          その他
        </button>
      </div>

      {searching && (
        <div className="sport-search card">
          <input
            className="input"
            type="search"
            aria-label="種目を検索"
            autoFocus
            maxLength={30}
            placeholder="種目を検索(例: ピックルボール)"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <ul className="sport-results" role="listbox" aria-label="種目">
            {matches.map((s) => (
              <li key={s.code}>
                <button type="button" role="option" aria-selected={value === s.code} onClick={() => choose(s.code)}>
                  {s.name}
                </button>
              </li>
            ))}
            {q && !exact && (
              <li>
                <button type="button" className="free" onClick={() => choose(OTHER_SPORT, query.trim())}>
                  「{query.trim()}」で作成
                </button>
              </li>
            )}
          </ul>
        </div>
      )}
    </div>
  );
}

/**
 * A long name (バスケットボール) is set smaller so it stays on one line instead of breaking
 * in the middle of the word. Names too long even for that wrap.
 */
function tileNameClass(name: string): string {
  if (name.length <= 6) return "tile-name";
  return name.length <= 9 ? "tile-name long" : "tile-name wrap";
}
