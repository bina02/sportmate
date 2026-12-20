import { useMemo } from "react";
import { StyleSheet, View } from "react-native";
import { todayInOkinawa } from "../lib/time";
import { C } from "./theme";
import { WheelBand, WheelColumn } from "./WheelPicker";

/** Youngest age that may sign up; the backend checks the same rule. */
const MIN_AGE = 13;
const FIRST_YEAR = 1900;
/** Where the wheels start before anything is picked. */
const START = { y: 2000, m: 1, d: 1 };
const ROWS = 5;

/** Latest birth date that is old enough today, as YYYY-MM-DD. */
function latestAllowedBirthDate(): string {
  const [y, m, d] = todayInOkinawa().split("-");
  // 13 years before a 29 February is not a leap day.
  const day = m === "02" && d === "29" ? "28" : d;
  return `${Number(y) - MIN_AGE}-${m}-${day}`;
}

type Ymd = { y: number; m: number; d: number };
const pad = (n: number) => String(n).padStart(2, "0");
const daysIn = (y: number, m: number) => new Date(y, m, 0).getDate();
const toKey = ({ y, m, d }: Ymd) => y * 10000 + m * 100 + d;

function parse(value: string): Ymd | null {
  const [y, m, d] = value.split("-").map(Number);
  return y && m && d ? { y, m, d } : null;
}

/** Keeps the day inside the month and the date no later than the latest allowed one. */
function clamp(date: Ymd, max: Ymd): Ymd {
  const fixed = { ...date, d: Math.min(date.d, daysIn(date.y, date.m)) };
  return toKey(fixed) > toKey(max) ? max : fixed;
}

/**
 * Birth date field for the sign-up form: year, month and day wheels right in the form,
 * so picking a date that is decades back takes a few flicks and no sheet. The value stays
 * empty, and the middle row muted, until the person turns a wheel or taps a row.
 */
export function BirthDateField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const max = useMemo(() => parse(latestAllowedBirthDate())!, []);
  const picked = parse(value);
  const current = picked ?? clamp(START, max);

  const years = useMemo(() => Array.from({ length: max.y - FIRST_YEAR + 1 }, (_, i) => FIRST_YEAR + i), [max.y]);
  const months = Array.from({ length: 12 }, (_, i) => i + 1);
  const days = Array.from({ length: daysIn(current.y, current.m) }, (_, i) => i + 1);

  const update = (changes: Partial<Ymd>) => {
    const next = clamp({ ...current, ...changes }, max);
    onChange(`${next.y}-${pad(next.m)}-${pad(next.d)}`);
  };

  return (
    <View style={s.box}>
      <View style={s.columns}>
        <WheelBand rows={ROWS} />
        <WheelColumn
          accessibilityLabel="年"
          width="38%"
          rows={ROWS}
          muted={!picked}
          items={years.map((y) => `${y}年`)}
          index={current.y - FIRST_YEAR}
          onIndex={(i) => update({ y: years[i] })}
        />
        <WheelColumn
          accessibilityLabel="月"
          width="28%"
          rows={ROWS}
          muted={!picked}
          items={months.map((m) => `${m}月`)}
          index={current.m - 1}
          onIndex={(i) => update({ m: i + 1 })}
        />
        <WheelColumn
          accessibilityLabel="日"
          width="28%"
          rows={ROWS}
          muted={!picked}
          items={days.map((d) => `${d}日`)}
          index={current.d - 1}
          onIndex={(i) => update({ d: i + 1 })}
        />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  box: { borderWidth: 1, borderColor: C.input, backgroundColor: C.surfaceSoft, borderRadius: 14, paddingVertical: 6 },
  columns: { flexDirection: "row", justifyContent: "center" },
});
