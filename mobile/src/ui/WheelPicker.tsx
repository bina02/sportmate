import { useEffect, useRef } from "react";
import { type NativeScrollEvent, type NativeSyntheticEvent, Pressable, ScrollView, type ScrollViewInstance, StyleSheet, Text, View } from "react-native";
import { C } from "./theme";

/** Height of one row of a wheel. */
export const WHEEL_ROW = 40;

type ColumnProps = {
  items: string[];
  /** Index of the row in the middle of the wheel. */
  index: number;
  onIndex: (index: number) => void;
  /** Rows shown at once; odd, so one sits in the middle. */
  rows: number;
  /** Shows the middle row in a muted color, for a field nothing has been picked in yet. */
  muted?: boolean;
  width: number | `${number}%`;
  accessibilityLabel: string;
};

/**
 * One column of a drum-roll picker: a scroll view that snaps to rows, with blank padding
 * above and below so the first and last items can reach the middle.
 */
export function WheelColumn({ items, index, onIndex, rows, muted, width, accessibilityLabel }: ColumnProps) {
  const ref = useRef<ScrollViewInstance>(null);
  // The row the wheel last came to rest on, so a re-render from that change does not scroll it again.
  const settled = useRef(index);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pad = ((rows - 1) / 2) * WHEEL_ROW;

  // Follows changes made from outside, such as the day moving from 31 to 30 when the month changes.
  useEffect(() => {
    if (index === settled.current) return;
    settled.current = index;
    ref.current?.scrollTo({ y: index * WHEEL_ROW, animated: true });
  }, [index]);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  // A short pause after the last scroll event is taken as the wheel coming to rest. This works
  // the same on iOS, Android and the web, where momentum events are not sent.
  const onScroll = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const y = e.nativeEvent.contentOffset.y;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      const next = Math.max(0, Math.min(items.length - 1, Math.round(y / WHEEL_ROW)));
      // Coming to rest where it already was (as after the first scroll into place) is no choice.
      if (next === settled.current) return;
      settled.current = next;
      onIndex(next);
    }, 120);
  };

  const select = (i: number) => {
    settled.current = i;
    ref.current?.scrollTo({ y: i * WHEEL_ROW, animated: true });
    onIndex(i);
  };

  return (
    <View style={{ width, height: rows * WHEEL_ROW }} accessibilityLabel={accessibilityLabel} accessibilityValue={{ text: items[index] }}>
      <ScrollView
        ref={ref}
        nestedScrollEnabled
        showsVerticalScrollIndicator={false}
        snapToInterval={WHEEL_ROW}
        decelerationRate="fast"
        scrollEventThrottle={16}
        onScroll={onScroll}
        contentOffset={{ x: 0, y: index * WHEEL_ROW }}
        // contentOffset is not honoured everywhere (the web), so the wheel is also put in place once laid out.
        onLayout={() => ref.current?.scrollTo({ y: settled.current * WHEEL_ROW, animated: false })}
        contentContainerStyle={{ paddingVertical: pad }}
      >
        {items.map((label, i) => {
          const distance = Math.abs(i - index);
          return (
            <Pressable key={label} onPress={() => select(i)} style={s.row} accessibilityRole="button">
              <Text
                style={[
                  s.text,
                  distance === 0 && s.current,
                  distance === 0 && muted && { color: C.muted },
                  { opacity: distance === 0 ? 1 : distance === 1 ? 0.5 : 0.22 },
                ]}
              >
                {label}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>
    </View>
  );
}

/** The rounded band behind the middle row of a set of wheel columns. */
export function WheelBand({ rows }: { rows: number }) {
  return <View pointerEvents="none" style={[s.band, { top: ((rows - 1) / 2) * WHEEL_ROW }]} />;
}

const s = StyleSheet.create({
  row: { height: WHEEL_ROW, alignItems: "center", justifyContent: "center" },
  text: { fontSize: 18, color: C.text },
  current: { fontSize: 19, fontWeight: "700" },
  band: { position: "absolute", left: 6, right: 6, height: WHEEL_ROW, borderRadius: 12, backgroundColor: C.input },
});
