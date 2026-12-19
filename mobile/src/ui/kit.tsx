/**
 * The building blocks of every screen, after the classes of the web app's app.css
 * (.card, .btn, .btn2, .chip, .tag, .field, .alert, ...), so screens read the same.
 */
import { Image } from "expo-image";
import { Children, Fragment, isValidElement, type ReactNode } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch as RNSwitch,
  Text,
  TextInput,
  View,
  type PressableProps,
  type StyleProp,
  type TextInputInstance,
  type TextInputProps,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from "react-native";
import { mediaUrl } from "../lib/config";
import { Icon, type IconName } from "./Icon";
import { SheetTrigger } from "./Sheet";
import { C, PAD, R } from "./theme";

// ---------- Text ----------

type TProps = TextProps & {
  muted?: boolean;
  small?: boolean;
  strong?: boolean;
  center?: boolean;
  color?: string;
  size?: number;
  weight?: TextStyle["fontWeight"];
};

/** Text in the app's colours. `muted` is the grey 13px line used under titles. */
export function T({ muted, small, strong, center, color, size, weight, style, ...rest }: TProps) {
  return (
    <Text
      {...rest}
      style={[
        s.text,
        muted && s.muted,
        small && { fontSize: 12 },
        strong && { fontWeight: "700" },
        center && { textAlign: "center" },
        color !== undefined && { color },
        size !== undefined && { fontSize: size },
        weight !== undefined && { fontWeight: weight },
        style,
      ]}
    />
  );
}

export const SectionTitle = ({ children, style }: { children: ReactNode; style?: StyleProp<TextStyle> }) => (
  <T style={[s.sectionTitle, style]}>{children}</T>
);
export const PageTitle = ({ children }: { children: ReactNode }) => <T style={s.pageTitle}>{children}</T>;

// ---------- Layout ----------

type BoxProps = { children?: ReactNode; style?: StyleProp<ViewStyle>; gap?: number };

export const Row = ({ children, style, gap = 8, wrap, between }: BoxProps & { wrap?: boolean; between?: boolean }) => (
  <View style={[s.row, { gap }, wrap && { flexWrap: "wrap" }, between && { justifyContent: "space-between" }, style]}>{children}</View>
);
export const Stack = ({ children, style, gap = 8 }: BoxProps) => <View style={[{ gap }, style]}>{children}</View>;
export const Grow = ({ children, style }: BoxProps) => <View style={[{ flex: 1, minWidth: 0 }, style]}>{children}</View>;

// ---------- Cards ----------

export type Tone = "soft" | "accent" | "warn" | "danger";
const CARD_TONES: Record<Tone, ViewStyle> = {
  soft: { backgroundColor: C.surfaceSoft, borderColor: C.surfaceSoft },
  accent: { backgroundColor: C.primarySoft, borderColor: C.primarySoft },
  warn: { backgroundColor: C.warnSoft, borderColor: C.warnLine },
  danger: { backgroundColor: C.dangerSoft, borderColor: C.dangerSoft },
};
const TITLE_TONES: Partial<Record<Tone, string>> = { accent: C.primaryStrong, warn: C.warn, danger: C.danger };

export function Card({
  children,
  tone,
  title,
  onPress,
  style,
  gap = 6,
}: BoxProps & { tone?: Tone; title?: ReactNode; onPress?: () => void }) {
  const body = (
    <>
      {title !== undefined && <T style={[s.cardTitle, tone && TITLE_TONES[tone] ? { color: TITLE_TONES[tone] } : null]}>{title}</T>}
      {children}
    </>
  );
  const cardStyle = [s.card, { gap }, tone && CARD_TONES[tone], style];
  if (onPress)
    return (
      <Pressable onPress={onPress} style={({ pressed }) => [cardStyle, pressed && { borderColor: C.input }]}>
        {body}
      </Pressable>
    );
  return <View style={cardStyle}>{body}</View>;
}

// ---------- Buttons ----------

type ButtonProps = {
  title: ReactNode;
  onPress?: () => void;
  disabled?: boolean;
  icon?: IconName;
  left?: ReactNode;
  style?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
};

/** The big main action (.btn). */
export function Button({ title, onPress, disabled, icon, left, style, textStyle, variant }: ButtonProps & { variant?: "warn" | "danger" }) {
  const bg = variant === "warn" ? C.warnStrong : variant === "danger" ? C.danger : C.primary;
  const fg = variant === "warn" ? "#1a1200" : C.onPrimary;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      style={({ pressed }) => [
        s.btn,
        { backgroundColor: bg },
        pressed && !variant && { backgroundColor: C.primaryHover },
        pressed && variant && { opacity: 0.85 },
        disabled && { backgroundColor: variant === "danger" ? C.dangerSoft : C.primaryDisabled },
        style,
      ]}
    >
      {left}
      {icon && <Icon name={icon} size={20} color={disabled ? C.muted : fg} />}
      <T style={[s.btnText, { color: disabled ? (variant === "danger" ? C.danger : C.muted) : fg }, textStyle]}>{title}</T>
    </Pressable>
  );
}

/** The secondary button (.btn2). */
export function Btn2({
  title,
  onPress,
  disabled,
  icon,
  left,
  style,
  textStyle,
  small,
  primary,
  danger,
  block,
  grow,
}: ButtonProps & { small?: boolean; primary?: boolean; danger?: boolean; block?: boolean; grow?: boolean }) {
  const fg = primary ? C.onPrimary : danger ? C.warn : C.text;
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole="button"
      style={({ pressed }) => [
        s.btn2,
        small && s.btn2Small,
        primary && { backgroundColor: C.primary, borderColor: C.primary },
        danger && { borderColor: C.warnLine },
        block && { alignSelf: "stretch" },
        grow && { flex: 1 },
        pressed && { backgroundColor: primary ? C.primaryHover : C.elevated },
        disabled && { opacity: 0.55 },
        style,
      ]}
    >
      {left}
      {icon && <Icon name={icon} size={small ? 16 : 18} color={fg} />}
      <T style={[{ color: fg, fontSize: small ? 13 : 14, fontWeight: "500" }, textStyle]} numberOfLines={1}>
        {title}
      </T>
    </Pressable>
  );
}

/** A link-looking button (.text-btn). */
export function TextBtn({
  title,
  onPress,
  muted,
  danger,
  small,
  disabled,
  style,
}: {
  title: ReactNode;
  onPress?: () => void;
  muted?: boolean;
  danger?: boolean;
  small?: boolean;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const color = muted ? C.muted : danger ? C.danger : C.primaryStrong;
  return (
    <Pressable onPress={onPress} disabled={disabled} hitSlop={8} style={({ pressed }) => [{ paddingVertical: 4 }, pressed && { opacity: 0.6 }, disabled && { opacity: 0.5 }, style]}>
      <T style={{ color, fontSize: small ? 12 : 14, fontWeight: small ? "700" : "400" }}>{title}</T>
    </Pressable>
  );
}

/** A round icon button for top bars (.icon-btn). */
export function IconButton({
  name,
  onPress,
  label,
  badge,
  color = C.text,
  size = 44,
}: {
  name: IconName;
  onPress?: () => void;
  label: string;
  badge?: number;
  color?: string;
  size?: number;
}) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityLabel={label}
      accessibilityRole="button"
      style={({ pressed }) => [s.iconBtn, { width: size, height: size }, pressed && { backgroundColor: C.surfaceSoft }]}
    >
      <Icon name={name} color={color} size={size < 40 ? 18 : 22} />
      {!!badge && <CountBadge count={badge} style={{ position: "absolute", top: 4, left: size / 2 + 4 }} />}
    </Pressable>
  );
}

export function CountBadge({ count, style }: { count: number; style?: StyleProp<ViewStyle> }) {
  return (
    <View style={[s.countBadge, style]}>
      <Text style={s.countBadgeText}>{count > 99 ? "99+" : count}</Text>
    </View>
  );
}

// ---------- Tags and chips ----------

const TAG_TONES = {
  blue: [C.primarySoft, C.primaryStrong],
  gray: [C.surfaceSoft, C.text2],
  warn: [C.warnSoft, C.warn],
  success: [C.successSoft, C.success],
  danger: [C.dangerSoft, C.danger],
  photo: ["rgba(255,255,255,0.18)", "#fff"],
  primary: [C.primary, "#fff"],
  practice: ["#f5b82e", "#3a2600"],
} as const;
export type TagTone = keyof typeof TAG_TONES;

export function Tag({ children, tone = "blue", small, style }: { children: ReactNode; tone?: TagTone; small?: boolean; style?: StyleProp<ViewStyle> }) {
  const [bg, fg] = TAG_TONES[tone];
  return (
    <View style={[s.tag, { backgroundColor: bg }, small && { paddingHorizontal: 7, paddingVertical: 1 }, style]}>
      <Text style={[s.tagText, { color: fg }, small && { fontSize: 11 }]} numberOfLines={1}>
        {children}
      </Text>
    </View>
  );
}

export function Chip({ label, on, onPress, badge, icon }: { label: ReactNode; on?: boolean; onPress?: () => void; badge?: number; icon?: IconName }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: !!on }}
      style={[s.chip, on && { backgroundColor: C.text, borderColor: C.text }]}
    >
      {icon && <Icon name={icon} size={15} color={on ? C.bg : C.text2} />}
      <Text style={[s.chipText, on && { color: C.bg, fontWeight: "700" }, icon && { marginLeft: 4 }]}>{label}</Text>
      {!!badge && <CountBadge count={badge} style={{ marginLeft: 6 }} />}
    </Pressable>
  );
}

/** A row of chips that scrolls sideways, edge to edge (.chips). */
export function Chips({ children, wrap }: { children: ReactNode; wrap?: boolean }) {
  if (wrap) return <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6 }}>{children}</View>;
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      style={{ marginHorizontal: -PAD, flexGrow: 0 }}
      contentContainerStyle={{ paddingHorizontal: PAD, gap: 8 }}
    >
      {children}
    </ScrollView>
  );
}

/** Two to four options side by side (.segmented). */
export function Segmented<V extends string>({
  options,
  value,
  onChange,
  small,
}: {
  options: readonly { value: V; label: string }[];
  value: V;
  onChange: (value: V) => void;
  small?: boolean;
}) {
  return (
    <View style={[s.segmented, small && { padding: 3, borderRadius: 12 }]} accessibilityRole="radiogroup">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable
            key={o.value}
            onPress={() => onChange(o.value)}
            accessibilityRole="radio"
            accessibilityState={{ checked: on }}
            style={[s.segment, small && { paddingVertical: 7, paddingHorizontal: 8, borderRadius: 9, flex: 0 }, on && { backgroundColor: C.primary }]}
          >
            <Text style={[s.segmentText, small && { fontSize: 12 }, on && { color: "#fff" }]} numberOfLines={1}>
              {o.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** Tabs with an underline (.underline-tabs / .tabs). */
export function UnderlineTabs<V extends string>({
  options,
  value,
  onChange,
}: {
  options: readonly { value: V; label: ReactNode }[];
  value: V;
  onChange: (value: V) => void;
}) {
  return (
    <View style={s.tabs}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable key={o.value} onPress={() => onChange(o.value)} style={[s.tab, on && { borderBottomColor: C.primary }]} accessibilityRole="tab" accessibilityState={{ selected: on }}>
            {typeof o.label === "string" ? <Text style={[s.tabText, on && { color: C.text }]}>{o.label}</Text> : o.label}
          </Pressable>
        );
      })}
    </View>
  );
}

// ---------- Forms ----------

/** A label above its input, with an optional hint below (.field). */
export function Field({
  label,
  hint,
  hintTone,
  right,
  children,
  strongLabel,
}: {
  label?: ReactNode;
  hint?: ReactNode;
  hintTone?: "success" | "danger";
  right?: ReactNode;
  children: ReactNode;
  /** The darker, bold label of the create forms. */
  strongLabel?: boolean;
}) {
  return (
    <View style={{ gap: 6 }}>
      {label !== undefined && (
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "baseline" }}>
          <T style={strongLabel ? s.fieldLabelStrong : s.fieldLabel}>{label}</T>
          {right}
        </View>
      )}
      {children}
      {hint !== undefined && hint !== null && hint !== false && (
        <T style={[{ fontSize: 12, color: C.muted }, hintTone === "success" && { color: C.success }, hintTone === "danger" && { color: C.danger }]}>{hint}</T>
      )}
    </View>
  );
}

export function Input({ style, multiline, ...props }: TextInputProps & { ref?: React.Ref<TextInputInstance> }) {
  return (
    <TextInput
      placeholderTextColor={C.faint}
      selectionColor={C.primary}
      keyboardAppearance="dark"
      {...props}
      multiline={multiline}
      style={[s.input, multiline && s.textarea, style]}
    />
  );
}

/** A choice from a list, shown as a field that opens a sheet (the web's <select>). */
export function Select<V extends string | number>({
  value,
  options,
  onChange,
  placeholder = "選択してください",
  title,
  compact,
  left,
}: {
  value: V | "" | null | undefined;
  options: readonly { value: V; label: string; disabled?: boolean }[];
  onChange: (value: V) => void;
  placeholder?: string;
  title?: string;
  compact?: boolean;
  left?: ReactNode;
}) {
  const current = options.find((o) => o.value === value);
  return (
    <SheetTrigger
      title={title ?? placeholder}
      trigger={(open) => (
        <Pressable onPress={open} style={[s.input, s.select, compact && s.selectCompact]} accessibilityRole="button">
          {left}
          <Text style={[s.inputText, !current && { color: C.muted }, compact && { fontSize: 14 }]} numberOfLines={1}>
            {current?.label ?? placeholder}
          </Text>
          <Icon name="down" size={14} color={C.muted} />
        </Pressable>
      )}
    >
      {(close) => (
        <ScrollView style={{ maxHeight: 420 }}>
          {options.map((o) => (
            <Pressable
              key={String(o.value)}
              disabled={o.disabled}
              onPress={() => {
                onChange(o.value);
                close();
              }}
              style={({ pressed }) => [s.option, pressed && { backgroundColor: C.surfaceSoft }]}
            >
              <Text style={[s.optionText, o.value === value && { color: C.primaryStrong, fontWeight: "700" }, o.disabled && { color: C.faint }]}>{o.label}</Text>
              {o.value === value && <Icon name="check" size={18} color={C.primaryStrong} />}
            </Pressable>
          ))}
        </ScrollView>
      )}
    </SheetTrigger>
  );
}

/** A checkbox with its label (.check). */
export function Check({ label, value, onChange, disabled }: { label: ReactNode; value: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <Pressable
      onPress={() => onChange(!value)}
      disabled={disabled}
      accessibilityRole="checkbox"
      accessibilityState={{ checked: value, disabled }}
      style={s.check}
    >
      <View style={[s.checkBox, value && { backgroundColor: C.primary, borderColor: C.primary }]}>{value && <Icon name="check" size={14} color="#fff" strokeWidth={3} />}</View>
      <T style={[{ fontSize: 15, flex: 1 }, disabled && { color: C.faint }]}>{label}</T>
    </Pressable>
  );
}

/** One choice of a group (a radio button with its label). */
export function Radio({ label, selected, onPress }: { label: ReactNode; selected: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="radio" accessibilityState={{ checked: selected }} style={s.check}>
      <View style={[s.checkBox, { borderRadius: 11 }, selected && { borderColor: C.primary }]}>
        {selected && <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: C.primary }} />}
      </View>
      <T style={{ fontSize: 15, flex: 1 }}>{label}</T>
    </Pressable>
  );
}

export function Switch({ value, onChange, disabled }: { value: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return <RNSwitch value={value} onValueChange={onChange} disabled={disabled} trackColor={{ true: C.primary, false: C.input }} thumbColor="#fff" ios_backgroundColor={C.input} />;
}

// ---------- Messages ----------

export function Alert({ tone = "error", children, style }: { tone?: "error" | "info" | "success"; children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const [bg, fg] = tone === "error" ? [C.dangerSoft, C.danger] : tone === "info" ? [C.primarySoft, C.primaryStrong] : [C.successSoft, C.success];
  return (
    <View style={[s.alert, { backgroundColor: bg }, style]} accessibilityRole="alert">
      <T style={{ color: fg, fontSize: 14 }}>{children}</T>
    </View>
  );
}

export function Loading({ label = "読み込み中…" }: { label?: string }) {
  return (
    <View style={{ paddingVertical: 40, alignItems: "center", gap: 10 }}>
      <ActivityIndicator color={C.muted} />
      <T muted style={{ fontSize: 14 }}>
        {label}
      </T>
    </View>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <View style={s.empty}>{typeof children === "string" ? <T muted style={{ fontSize: 14, textAlign: "center" }}>{children}</T> : children}</View>;
}

// ---------- People ----------

type Person = { nickname: string; avatar_url?: string | null };
const AVATAR_SIZES = { sm: [28, 12], md: [36, 14], lg: [72, 28], xl: [96, 38], chat: [54, 20], home: [42, 17] } as const;

/** A round picture, or the first letter of the nickname when there is none. */
export function Avatar({ person, size = "md", ring, style }: { person: Person; size?: keyof typeof AVATAR_SIZES; ring?: boolean; style?: StyleProp<ViewStyle> }) {
  const [px, font] = AVATAR_SIZES[size];
  const uri = mediaUrl(person.avatar_url);
  return (
    <View
      style={[
        s.avatar,
        { width: px, height: px, borderRadius: px / 2 },
        ring && { borderWidth: size === "xl" ? 3 : 2, borderColor: C.primary },
        style,
      ]}
    >
      {uri ? (
        <Image source={{ uri }} style={{ width: "100%", height: "100%" }} contentFit="cover" />
      ) : (
        <Text style={{ color: C.primaryStrong, fontWeight: "700", fontSize: font }}>{person.nickname.slice(0, 1)}</Text>
      )}
    </View>
  );
}

// ---------- Lists ----------

/** Key/value rows on a card (.facts). */
export function Facts({ rows, gap = 8 }: { rows: ([ReactNode, ReactNode] | false | null | undefined)[]; gap?: number }) {
  return (
    <View style={{ gap }}>
      {rows.filter(Boolean).map((row, i) => {
        const [k, v] = row as [ReactNode, ReactNode];
        return (
          <View key={i} style={{ flexDirection: "row", justifyContent: "space-between", gap: 16 }}>
            <T muted style={{ fontSize: 14 }}>
              {k}
            </T>
            <View style={{ flexShrink: 1, alignItems: "flex-end", gap: 2 }}>{typeof v === "string" || typeof v === "number" ? <T style={{ fontSize: 14, textAlign: "right" }}>{v}</T> : v}</View>
          </View>
        );
      })}
    </View>
  );
}

/** Rows with a line between them (.list). */
export function List({ children }: { children: ReactNode }) {
  const items = Children.toArray(children).filter((c) => isValidElement(c));
  return (
    <View>
      {items.map((child, i) => (
        <Fragment key={i}>
          {child}
          <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: C.lineSoft }} />
        </Fragment>
      ))}
    </View>
  );
}

export function ListRow({ children, onPress, style }: { children: ReactNode; onPress?: PressableProps["onPress"]; style?: StyleProp<ViewStyle> }) {
  if (!onPress) return <View style={[s.listRow, style]}>{children}</View>;
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [s.listRow, pressed && { opacity: 0.7 }, style]}>
      {children}
    </Pressable>
  );
}

/** A row that opens another screen (.setting-link). */
export function LinkRow({ label, onPress, right }: { label: ReactNode; onPress: () => void; right?: ReactNode }) {
  return (
    <Pressable onPress={onPress} style={({ pressed }) => [s.settingLink, pressed && { opacity: 0.7 }]}>
      <T style={{ fontSize: 15 }}>{label}</T>
      {right ?? <T muted>›</T>}
    </Pressable>
  );
}

export const Divider = ({ style }: { style?: StyleProp<ViewStyle> }) => <View style={[{ height: 1, backgroundColor: C.lineSoft }, style]} />;

export const s = StyleSheet.create({
  text: { color: C.text, fontSize: 15 },
  muted: { color: C.muted, fontSize: 13 },
  sectionTitle: { fontSize: 16, fontWeight: "800", marginTop: 8 },
  pageTitle: { fontSize: 24, fontWeight: "900", lineHeight: 34 },
  row: { flexDirection: "row", alignItems: "center" },
  card: { borderWidth: 1, borderColor: C.lineSoft, backgroundColor: C.surface, borderRadius: R.card, padding: 14 },
  cardTitle: { fontWeight: "700" },
  btn: { height: 54, borderRadius: 16, alignItems: "center", justifyContent: "center", flexDirection: "row", gap: 6, alignSelf: "stretch" },
  btnText: { fontSize: 16, fontWeight: "700" },
  btn2: {
    height: 44,
    paddingHorizontal: 14,
    borderRadius: R.control,
    borderWidth: 1,
    borderColor: C.input,
    backgroundColor: C.surfaceSoft,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
  },
  btn2Small: { height: 36, paddingHorizontal: 12 },
  iconBtn: { borderRadius: 22, alignItems: "center", justifyContent: "center" },
  countBadge: { minWidth: 18, height: 18, paddingHorizontal: 5, borderRadius: 9, backgroundColor: C.badge, alignItems: "center", justifyContent: "center" },
  countBadgeText: { color: "#fff", fontSize: 11, fontWeight: "700" },
  tag: { paddingHorizontal: 8, paddingVertical: 2, borderRadius: 6, alignSelf: "flex-start" },
  tagText: { fontSize: 12, fontWeight: "700" },
  chip: {
    height: 36,
    paddingHorizontal: 12,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: C.line,
    backgroundColor: C.surfaceSoft,
    flexDirection: "row",
    alignItems: "center",
  },
  chipText: { fontSize: 13, fontWeight: "500", color: C.text2 },
  segmented: { flexDirection: "row", backgroundColor: C.surfaceSoft, borderRadius: 14, padding: 4 },
  segment: { flex: 1, paddingVertical: 10, borderRadius: 11, alignItems: "center" },
  segmentText: { color: C.muted, fontSize: 13, fontWeight: "700" },
  tabs: { flexDirection: "row", borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  tab: { flex: 1, minHeight: 44, alignItems: "center", justifyContent: "center", borderBottomWidth: 2, borderBottomColor: "transparent", marginBottom: -1, flexDirection: "row" },
  tabText: { fontSize: 14, fontWeight: "700", color: C.faint },
  fieldLabel: { fontSize: 13, color: C.muted },
  fieldLabelStrong: { fontSize: 13, color: C.text2, fontWeight: "700" },
  input: {
    minHeight: 44,
    borderWidth: 1,
    borderColor: C.input,
    backgroundColor: C.surfaceSoft,
    borderRadius: 12,
    paddingHorizontal: 12,
    fontSize: 16,
    color: C.text,
  },
  inputText: { fontSize: 16, color: C.text, flex: 1 },
  textarea: { minHeight: 96, paddingTop: 10, paddingBottom: 10, textAlignVertical: "top" },
  select: { flexDirection: "row", alignItems: "center", gap: 8 },
  selectCompact: { minHeight: 36, height: 36, borderRadius: R.control, alignSelf: "flex-start" },
  option: { minHeight: 48, flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: C.line },
  optionText: { fontSize: 16, color: C.text },
  check: { flexDirection: "row", alignItems: "center", gap: 10, minHeight: 44 },
  checkBox: { width: 22, height: 22, borderRadius: 6, borderWidth: 2, borderColor: C.input, alignItems: "center", justifyContent: "center" },
  alert: { borderRadius: 10, paddingVertical: 10, paddingHorizontal: 12 },
  empty: { paddingVertical: 32, alignItems: "center", gap: 12 },
  avatar: { backgroundColor: C.primarySoft, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  listRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 10 },
  settingLink: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
});
