import { useState } from "react";
import { OTHER_SPORT } from "../../hooks/useReferenceData";
import type { Sport } from "../../types/api";
import { normalize } from "./SportPicker";

type Props = {
  sports: Sport[];
  /** Sport code, "" for every sport. */
  value: string;
  onSelect: (code: string) => void;
};

/**
 * The sport chips on さがす: すべて and the featured sports (the same six as the game
 * form), and その他, which opens a search over every other sport.
 */
export function SportFilter({ sports, value, onSelect }: Props) {
  const [searching, setSearching] = useState(false);
  const [query, setQuery] = useState("");

  const featured = sports.filter((s) => s.featured);
  const chosen = sports.find((s) => s.code === value);
  // A sport picked from the search stays visible as its own selected chip.
  const searched = chosen && !chosen.featured ? chosen : undefined;
  // Games whose host typed their own sport are filed under "other".
  const label = (s: Sport) => (s.code === OTHER_SPORT ? "その他の種目" : s.name);

  const q = normalize(query);
  const rest = sports.filter((s) => !s.featured);
  const matches = q ? rest.filter((s) => normalize(label(s)).includes(q) || s.code.includes(q)) : rest;

  const choose = (code: string) => {
    onSelect(code);
    setSearching(false);
    setQuery("");
  };

  return (
    <>
      <div className="chips" role="group" aria-label="種目">
        <button className="chip" aria-pressed={value === ""} onClick={() => choose("")}>
          すべて
        </button>
        {featured.map((s) => (
          <button key={s.code} className="chip" aria-pressed={value === s.code} onClick={() => choose(s.code)}>
            {s.name}
          </button>
        ))}
        {searched && (
          <button className="chip" aria-pressed="true" onClick={() => setSearching(true)}>
            {label(searched)}
          </button>
        )}
        <button className="chip" aria-expanded={searching} onClick={() => setSearching(!searching)}>
          その他 {searching ? "▴" : "▾"}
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
                  {label(s)}
                </button>
              </li>
            ))}
            {matches.length === 0 && <li className="muted">該当する種目がありません</li>}
          </ul>
        </div>
      )}
    </>
  );
}
