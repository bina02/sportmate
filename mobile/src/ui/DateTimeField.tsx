import DateTimePicker, { DateTimePickerAndroid } from "@react-native-community/datetimepicker";
import { useState } from "react";
import { Platform, Pressable, Text } from "react-native";
import { Icon } from "./Icon";
import { Button, s as kit } from "./kit";
import { Sheet } from "./Sheet";
import { C } from "./theme";

const pad = (n: number) => String(n).padStart(2, "0");
const toDateString = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const toTimeString = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

function parse(mode: "date" | "time", value: string): Date {
  const now = new Date();
  if (mode === "date") {
    const [y, m, d] = value.split("-").map(Number);
    return y ? new Date(y, m - 1, d) : now;
  }
  const [h, min] = value.split(":").map(Number);
  const d = new Date(now);
  if (!Number.isNaN(h)) d.setHours(h, min || 0, 0, 0);
  return d;
}

const show = (mode: "date" | "time", value: string) => {
  if (!value) return mode === "date" ? "年 / 月 / 日を選択" : "--:--";
  if (mode === "time") return value;
  const [y, m, d] = value.split("-");
  return `${y}/${m}/${d}`;
};

type Props = {
  mode: "date" | "time";
  /** "YYYY-MM-DD" or "HH:MM", like the web's date and time inputs. */
  value: string;
  onChange: (value: string) => void;
  /** "YYYY-MM-DD" bounds for dates. */
  min?: string;
  max?: string;
  minuteInterval?: 1 | 5 | 10 | 15 | 30;
};

/**
 * A date or time field. Android opens its own dialog; iOS shows the wheel in a sheet
 * with a 決定 button, so a scroll through the wheel is not taken as the answer.
 */
export function DateTimeField({ mode, value, onChange, min, max, minuteInterval }: Props) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Date>(() => parse(mode, value));
  const format = mode === "date" ? toDateString : toTimeString;
  const bounds = {
    minimumDate: min ? parse("date", min) : undefined,
    maximumDate: max ? parse("date", max) : undefined,
  };

  const press = () => {
    if (Platform.OS === "android") {
      DateTimePickerAndroid.open({
        mode,
        value: parse(mode, value),
        is24Hour: true,
        ...bounds,
        onValueChange: (_e, date) => onChange(format(date)),
      });
      return;
    }
    setDraft(parse(mode, value));
    setOpen(true);
  };

  return (
    <>
      <Pressable onPress={press} style={[kit.input, kit.select]} accessibilityRole="button">
        <Icon name={mode === "date" ? "calendar" : "calendar"} size={16} color={C.muted} />
        <Text style={[kit.inputText, !value && { color: C.muted }]}>{show(mode, value)}</Text>
      </Pressable>
      {open && (
        <Sheet title={mode === "date" ? "日付を選ぶ" : "時刻を選ぶ"} onClose={() => setOpen(false)}>
          <DateTimePicker
            mode={mode}
            value={draft}
            display={mode === "date" ? "inline" : "spinner"}
            themeVariant="dark"
            locale="ja-JP"
            minuteInterval={minuteInterval}
            {...bounds}
            onValueChange={(_e, date) => setDraft(date)}
          />
          <Button
            title="決定"
            onPress={() => {
              onChange(format(draft));
              setOpen(false);
            }}
          />
        </Sheet>
      )}
    </>
  );
}
