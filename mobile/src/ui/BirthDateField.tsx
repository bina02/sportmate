import { todayInOkinawa } from "../lib/time";
import { DateTimeField } from "./DateTimeField";

/** Youngest age that may sign up; the backend checks the same rule. */
const MIN_AGE = 13;

/** Latest birth date that is old enough today, as YYYY-MM-DD. */
function latestAllowedBirthDate(): string {
  const [y, m, d] = todayInOkinawa().split("-");
  // 13 years before a 29 February is not a leap day.
  const day = m === "02" && d === "29" ? "28" : d;
  return `${Number(y) - MIN_AGE}-${m}-${day}`;
}

/** Birth date field for the sign-up form. */
export function BirthDateField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return <DateTimeField mode="date" value={value} onChange={onChange} min="1900-01-01" max={latestAllowedBirthDate()} />;
}
