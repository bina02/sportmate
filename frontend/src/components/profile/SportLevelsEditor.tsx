import { useState } from "react";
import { SKILL_LEVEL_LABELS } from "../../labels";
import type { SkillLevel, Sport } from "../../types/api";
import { normalize } from "../game/SportPicker";
import { Icon } from "../ui/Icon";

type Props = {
  /** Every sport a profile can list (not その他). */
  sports: Sport[];
  /** sport code -> level */
  value: Record<string, SkillLevel>;
  onChange: (code: string, level: SkillLevel | null) => void;
};

/** The sports the player has chosen, each with a level; more are added by search. */
export function SportLevelsEditor({ sports, value, onChange }: Props) {
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");

  const chosen = sports.filter((s) => s.code in value);
  const q = normalize(query);
  const addable = sports.filter((s) => !(s.code in value) && (!q || normalize(s.name).includes(q) || s.code.includes(q)));

  const add = (code: string) => {
    onChange(code, "BEGINNER");
    setAdding(false);
    setQuery("");
  };

  return (
    <div className="stack">
      {chosen.length > 0 && (
        <div className="card sport-levels">
          {chosen.map((s) => (
            <div key={s.code} className="row between">
              <span className="sport-name">{s.name}</span>
              <div className="row tight">
                <select
                  className="select compact"
                  aria-label={`${s.name}のレベル`}
                  value={value[s.code]}
                  onChange={(e) => onChange(s.code, e.target.value as SkillLevel)}
                >
                  {Object.entries(SKILL_LEVEL_LABELS).map(([level, label]) => (
                    <option key={level} value={level}>
                      {label}
                    </option>
                  ))}
                </select>
                <button type="button" className="icon-btn small" aria-label={`${s.name}を外す`} onClick={() => onChange(s.code, null)}>
                  <Icon name="close" size={18} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {adding ? (
        <div className="sport-search card">
          <input
            className="input"
            type="search"
            aria-label="種目を検索"
            autoFocus
            maxLength={30}
            placeholder="種目を検索(例: フットサル)"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <ul className="sport-results" role="listbox" aria-label="追加する種目">
            {addable.map((s) => (
              <li key={s.code}>
                <button type="button" role="option" aria-selected="false" onClick={() => add(s.code)}>
                  {s.name}
                </button>
              </li>
            ))}
            {addable.length === 0 && <li className="muted">見つかりませんでした</li>}
          </ul>
          <button type="button" className="text-btn muted self-start" onClick={() => setAdding(false)}>
            閉じる
          </button>
        </div>
      ) : (
        <button type="button" className="btn2 block" onClick={() => setAdding(true)}>
          + 種目を追加
        </button>
      )}
    </div>
  );
}
