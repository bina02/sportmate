import { todayInOkinawa } from "../../time";

/** Youngest age that may sign up; the backend checks the same rule. */
const MIN_AGE = 13;

/** Latest birth date that is old enough today, as YYYY-MM-DD. */
function latestAllowedBirthDate(): string {
  const [y, m, d] = todayInOkinawa().split("-");
  // 13 years before a 29 February is not a leap day.
  const day = m === "02" && d === "29" ? "28" : d;
  return `${Number(y) - MIN_AGE}-${m}-${day}`;
}

/**
 * Birth date field for the signup forms. iOS Safari draws an empty date input with
 * today's date in it, which reads as a prefilled (and invalid) answer, so while the
 * value is empty the native text is hidden and a hint is shown in its place.
 */
export function BirthDateInput({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <span className="date-input">
      <input
        className={`input${value ? "" : " is-empty"}`}
        type="date"
        required
        min="1900-01-01"
        max={latestAllowedBirthDate()}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      {!value && (
        <span className="date-input-placeholder" aria-hidden="true">
          年 / 月 / 日を選択
        </span>
      )}
    </span>
  );
}
