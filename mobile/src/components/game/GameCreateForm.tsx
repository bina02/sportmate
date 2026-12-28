import { router } from "expo-router";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Text, View, type ScrollViewInstance } from "react-native";
import { gameFormErrorMessage, gameValidationError, photoErrorMessage } from "../../api/errors";
import { getOverlappingGames } from "../../api/participations";
import { SportPicker } from "../../components/game/SportPicker";
import { PlacePicker, VenueMap } from "../../components/place/PlacePicker";
import { CoachNote } from "../../components/practice/PracticeSpot";
import { Steps } from "../../components/welcome/StepsBar";
import { TAGLINE_MAX, useGameForm, type AreaLookup, type GameDraft } from "../../hooks/useGameForm";
import { OTHER_SPORT, useReferenceData } from "../../hooks/useReferenceData";
import { basicsProblem, fieldRef, rosterProblem, showField, timeFieldsProblem, type FormProblem } from "../../lib/gameFormCheck";
import { BOOKING_STATUS_LABELS, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../../lib/labels";
import { BOOKING_DEADLINE_BEFORE_MS, bookingDeadline, endsNextDay, formatDayTime, formatGameTime, gameTimeProblem, okinawaDate, toGameTimes, todayInOkinawa } from "../../lib/time";
import { savePracticeGame } from "../../lib/tutorial";
import { usePhoneGate } from "../../phone/PhoneVerification";
import type { BookingStatus, GameLevel } from "../../types/api";
import { DateTimeField } from "../../ui/DateTimeField";
import { Alert, Btn2, Button, Card, Check, Chip, Facts, Field, Input, Radio, Row, Segmented, Select, T, Tag, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { SportCover } from "../../ui/SportCover";
import { C, R } from "../../ui/theme";

// Three steps to fill in, then one to read it all back before it goes public.
const STEPS = 4;
type Step = 1 | 2 | 3 | 4;

const LEVELS = (Object.keys(GAME_LEVEL_LABELS) as GameLevel[]).map((value) => ({ value, label: GAME_LEVEL_LABELS[value] }));

// What the coach says above each step of the practice.
const COACH: Record<Step, string> = {
  1: "まずは自分で試合を作ってみましょう。本番と同じ画面です。練習なので、誰にも公開されません。",
  2: "日時と場所を決めます。登録会場か、公園やビーチなら地図で場所を選べます。",
  3: "人数と参加の条件です。承認制にすると、ホストが参加者を選べます。",
  4: "最後に内容を確かめて公開します。練習なので、押しても誰にも公開されません。",
};

/**
 * Post a game: what, when and where, who can join, then a last look before publishing.
 * With `practice`, the same screens are step 1 of the tutorial: the coach explains each
 * step, nothing is sent, and the game is kept on this device to show it back.
 */
export function GameCreateForm({ practice = false }: { practice?: boolean }) {
  const { sports } = useReferenceData();
  const form = useGameForm(sports, practice ? { date: okinawaDate(1) } : undefined);
  const { requireVerifiedPhone } = usePhoneGate();
  const { draft } = form;
  const [step, setStep] = useState<Step>(1);
  // A problem with the date and time, shown on step 2 next to the times.
  const [timeError, setTimeError] = useState<string | null>(null);
  // Something missing or out of range on the step shown, said above its button.
  const [formError, setFormError] = useState<string | null>(null);
  // Asking the server whether the host already has a game at that time.
  const [checking, setChecking] = useState(false);
  const scroll = useRef<ScrollViewInstance>(null);

  const update: typeof form.update = (changes) => {
    setTimeError(null);
    setFormError(null);
    form.update(changes);
  };

  const go = (to: Step) => {
    setFormError(null);
    setStep(to);
    scroll.current?.scrollTo({ y: 0, animated: false });
  };
  const backToTimes = (message: string) => {
    setTimeError(message);
    go(2);
  };

  const next = async () => {
    if (checking) return;
    // On step 2 the date and time come first, in the order of the fields on screen.
    const problem = step === 2 && !timeFieldsProblem(draft) ? gameTimeProblem(draft.date, draft.startTime, draft.endTime) : null;
    if (problem) {
      setFormError(null);
      setTimeError(problem);
      return;
    }
    const missing = stepProblem(step, draft, form.areaLookup);
    if (missing) {
      setFormError(missing.message);
      showField(missing);
      return;
    }
    if (step === 2 && !practice) {
      // The host's own games: said here, where the time is chosen.
      const clash = await overlappingGame(draft, setChecking);
      if (clash) {
        setTimeError(clash);
        return;
      }
    }
    go((step + 1) as Step);
  };
  const submit = () => {
    // The start may have passed while the host was filling in the rest.
    const problem = gameTimeProblem(draft.date, draft.startTime, draft.endTime);
    if (problem) {
      backToTimes(problem);
      return;
    }
    if (practice) {
      savePracticeGame({
        sport: { code: draft.sport, name: coverSport?.name ?? "" },
        title: draft.title.trim(),
        date: draft.date,
        startTime: draft.startTime,
        endTime: draft.endTime,
        place: (draft.placeMode === "venue" ? venue?.name : draft.pin.note.trim()) ?? "",
        area: (draft.placeMode === "venue" ? venue?.area : draft.pin.area) ?? "",
        capacity: Number(draft.capacity),
        skillLevel: draft.skillLevel,
        joinPolicy: draft.joinPolicy,
        tagline: draft.tagline.trim() || undefined,
        minPlayers: Number(minPlayers) || undefined,
        feeNote: draft.feeNote.trim() || undefined,
        notes: draft.notes.trim() || undefined,
      });
      router.replace("/practice/mine");
      return;
    }
    requireVerifiedPhone(() =>
      form.submit((error) => {
        const invalid = gameValidationError(error);
        if (invalid?.step === 1) {
          form.saving.reset();
          backToTimes(invalid.message);
        }
      }),
    );
  };

  // 人数が集まり次第予約 needs time to fill the game and book before the 24-hour deadline.
  const startsAt = draft.date && draft.startTime && draft.endTime ? toGameTimes(draft.date, draft.startTime, draft.endTime).starts_at : null;
  // Same rule as the server: a player and their guests fit beside the host.
  const guestLimit = guestLimitFor(Number(draft.capacity) || 0);
  // The host may fill every seat but their own.
  const hostGuestLimit = Math.max(0, (Number(draft.capacity) || 0) - 1);
  // Read once when the form opens: close enough for a check that is made again on publish.
  const [openedAt] = useState(() => Date.now());
  const canWaitToBook = startsAt !== null && new Date(startsAt).getTime() - openedAt > BOOKING_DEADLINE_BEFORE_MS;
  useEffect(() => {
    if (!canWaitToBook && draft.bookingStatus === "PENDING") form.update({ bookingStatus: "BOOKED" });
  }, [canWaitToBook, draft.bookingStatus, form]);

  const chosen = sports.find((s) => s.code === draft.sport);
  const coverSport = draft.sport ? { code: draft.sport, name: draft.sport === OTHER_SPORT ? draft.sportName || "その他" : (chosen?.name ?? "") } : null;

  const venue = form.venues.find((v) => String(v.id) === draft.venueId);
  const minPlayers = draft.minPlayers || (form.sportMinimum ? String(Math.min(form.sportMinimum, Number(draft.capacity) || form.sportMinimum)) : "");

  const footer =
    step === 4 ? (
      <>
        {form.saving.isError && <Alert>{gameFormErrorMessage(form.saving.error)}</Alert>}
        <Button title={form.saving.isPending ? "公開中…" : practice ? "この内容で公開する(練習)" : "この内容で公開する"} disabled={form.saving.isPending} onPress={submit} />
      </>
    ) : (
      <>
        {formError && <Alert>{formError}</Alert>}
        <Button title={step === 2 && checking ? "予定を確認中…" : step === 3 ? "内容を確認する" : "次へ"} disabled={checking} onPress={next} />
      </>
    );

  return (
    <Screen
      title={
        practice ? (
          <Row gap={8}>
            <Text style={{ color: C.text, fontSize: 17, fontWeight: "700" }}>試合を作る</Text>
            <Tag tone="practice">練習</Tag>
          </Row>
        ) : (
          "試合を作る"
        )
      }
      back={step === 1 ? (practice ? "/" : true) : undefined}
      below={<View style={{ paddingTop: 4 }}><Steps total={STEPS} current={step} /></View>}
      actions={step > 1 ? <TextBtn title="戻る" onPress={() => go((step - 1) as Step)} /> : undefined}
      footer={footer}
      scrollRef={scroll}
      bodyStyle={{ gap: 16 }}
    >
      {practice && <CoachNote>{COACH[step]}</CoachNote>}
      {step === 1 && (
        <>
          <Question>{"どんな試合を\n開きますか？"}</Question>
          <Field label="種目" strongLabel>
            <SportPicker
              sports={sports}
              value={draft.sport}
              customName={draft.sportName}
              onSelect={(code, name) => {
                setFormError(null);
                form.setSport(code, name);
              }}
            />
          </Field>
          <Field label="タイトル" strongLabel>
            <Input ref={fieldRef("game-title")} maxLength={60} autoComplete="off" placeholder="例: 週末フットサルしませんか" value={draft.title} onChangeText={(title) => update({ title })} />
          </Field>
          <Field
            label="ひとこと"
            strongLabel
            right={
              <T muted small>
                任意・{draft.tagline.length} / {TAGLINE_MAX}
              </T>
            }
            hint="一覧でタイトルの下に表示されます。持ち物やルールはあとの画面で書けます。"
          >
            <Input maxLength={TAGLINE_MAX} autoComplete="off" placeholder="例: 初心者歓迎！終わったらご飯行きましょう" value={draft.tagline} onChangeText={(tagline) => update({ tagline })} />
          </Field>

          {coverSport && (
            <Field
              label="カバー"
              strongLabel
              hint={
                practice
                  ? "本番では自分の写真もアップロードできます。"
                  : form.cover
                  ? "公開するとアップロードされます。あとから試合ページで変更できます。"
                  : "アップロードしなければ、種目の写真(写真がない種目は種目名と色)がカバーになります。"
              }
            >
              <View style={{ height: 150 }}>
                <SportCover sport={coverSport} photo={form.cover?.preview} variant="card" />
              </View>
              {!practice && (
              <Row wrap>
                <Btn2
                  small
                  title={form.coverPicking.isPending ? "読み込み中…" : form.cover ? "写真を変更" : "写真をアップロード"}
                  disabled={form.coverPicking.isPending}
                  onPress={form.chooseCover}
                />
                {form.cover && <TextBtn muted title="種目の写真に戻す" onPress={form.clearCover} />}
              </Row>
              )}
              {form.coverPicking.isError && <Alert>{photoErrorMessage(form.coverPicking.error)}</Alert>}
            </Field>
          )}
        </>
      )}

      {step === 2 && (
        <>
          <Question>いつ、どこで？</Question>
          <Field label="日付" strongLabel>
            <DateTimeField mode="date" value={draft.date} min={todayInOkinawa()} onChange={(date) => update({ date })} />
          </Field>
          <Row gap={12}>
            <View style={{ flex: 1 }}>
              <Field label="開始" strongLabel>
                <DateTimeField mode="time" minuteInterval={5} value={draft.startTime} onChange={(startTime) => update({ startTime })} />
              </Field>
            </View>
            <View style={{ flex: 1 }}>
              <Field label="終了" strongLabel>
                <DateTimeField mode="time" minuteInterval={5} value={draft.endTime} onChange={(endTime) => update({ endTime })} />
              </Field>
            </View>
          </Row>
          {!timeError && endsNextDay(draft.startTime, draft.endTime) && (
            <T muted small>
              終了は翌日の{draft.endTime}です(日をまたぐ試合)。
            </T>
          )}
          {timeError && <Alert>{timeError}</Alert>}

          <Field label="場所" strongLabel>
            <Row wrap>
              <Chip label="登録会場から選ぶ" on={draft.placeMode === "venue"} onPress={() => update({ placeMode: "venue" })} />
              <Chip label="公園・ビーチなど" on={draft.placeMode === "pin"} onPress={() => update({ placeMode: "pin" })} />
            </Row>
            {draft.placeMode === "venue" ? (
              <View style={{ gap: 8 }}>
                <Select
                  title="会場"
                  placeholder={draft.sport ? "会場を選択" : "先に種目を選んでください"}
                  value={draft.venueId}
                  options={form.venues.map((v) => ({ value: String(v.id), label: `${v.name}${v.area ? `(${v.area})` : ""}` }))}
                  onChange={(venueId) => update({ venueId })}
                />
                {venue?.lat && venue.lng && <VenueMap at={{ lat: Number(venue.lat), lng: Number(venue.lng) }} name={venue.name} />}
              </View>
            ) : (
              <View style={{ gap: 8 }}>
                <PlacePicker
                  value={draft.pin.lat ? { lat: Number(draft.pin.lat), lng: Number(draft.pin.lng) } : null}
                  onPick={form.pickPlace}
                  onUseCurrentPosition={form.pinCurrentPosition}
                  locating={form.locating}
                />
                <Input
                  ref={fieldRef("game-place-note")}
                  accessibilityLabel="場所の説明"
                  maxLength={200}
                  placeholder="例: 北谷公園 北側のバスケコート"
                  value={draft.pin.note}
                  onChangeText={(note) => update({ pin: { ...draft.pin, note } })}
                />
                {!!draft.pin.lat && <PinArea area={draft.pin.area} lookup={form.areaLookup} onRetry={form.retryArea} />}
                <T muted small>
                  場所の説明は、地図で選んだ場所から自動で入ります。必要なら書き換えてください。
                </T>
              </View>
            )}
          </Field>
        </>
      )}

      {step === 3 && (
        <>
          <Question>募集の条件</Question>
          <Row gap={12} style={{ alignItems: "flex-start" }}>
            <View style={{ flex: 1 }}>
              <Field label="定員(自分を含む)" strongLabel>
                <Input ref={fieldRef("game-capacity")} keyboardType="number-pad" maxLength={3} value={draft.capacity} onChangeText={(capacity) => update({ capacity })} />
              </Field>
            </View>
            <View style={{ flex: 1 }}>
              <Field label="最少人数" strongLabel>
                <Input
                  ref={fieldRef("game-min-players")}
                  keyboardType="number-pad"
                  maxLength={3}
                  placeholder={form.sportMinimum ? String(Math.min(form.sportMinimum, Number(draft.capacity) || form.sportMinimum)) : ""}
                  value={draft.minPlayers}
                  onChangeText={(minPlayers) => update({ minPlayers })}
                />
              </Field>
            </View>
          </Row>
          <Field label="レベル" strongLabel>
            <Segmented options={LEVELS} value={draft.skillLevel} onChange={(skillLevel) => update({ skillLevel })} />
          </Field>
          <Field label="参加費(任意)" strongLabel>
            <Input maxLength={100} placeholder="例: 1人500円(コート代の割り勘)" value={draft.feeNote} onChangeText={(feeNote) => update({ feeNote })} />
          </Field>
          <Field label="参加方式" strongLabel>
            <Radio label="自由参加・申し込み順にすぐ確定" selected={draft.joinPolicy === "FREE"} onPress={() => update({ joinPolicy: "FREE" })} />
            <Radio label="承認制・ホストの承認で参加" selected={draft.joinPolicy === "APPROVAL"} onPress={() => update({ joinPolicy: "APPROVAL" })} />
          </Field>
          <Field label="同行者(アプリ未登録の友達)" strongLabel hint="同行者の分も席が埋まります。同行者が来なかったときは、連れてきた人の無断欠席として記録されます。">
            <Select
              title="1人が連れてこられる同行者"
              value={Math.min(draft.maxGuests, guestLimit)}
              options={[
                { value: 0, label: "受け付けない" },
                ...guestChoices(guestLimit).map((n) => ({ value: n, label: `1人につき${n}人まで${n > guestLimit ? "(定員が少ないため不可)" : ""}`, disabled: n > guestLimit })),
              ]}
              onChange={(maxGuests) => update({ maxGuests })}
            />
          </Field>
          {draft.maxGuests > 0 && guestLimit > 0 && draft.joinPolicy === "FREE" && (
            <Check label="同行者つきの申し込みだけ承認制にする" value={draft.guestsNeedApproval} onChange={(guestsNeedApproval) => update({ guestsNeedApproval })} />
          )}
          <Field label="あなた(ホスト)の同行者" strongLabel hint="投稿した時点でその分の席が埋まります。あとから試合ページで増減できます。">
            <Select
              title="あなた(ホスト)の同行者"
              value={Math.min(draft.hostGuests, hostGuestLimit)}
              options={[
                { value: 0, label: "なし" },
                ...Array.from({ length: hostGuestLimit }, (_, i) => ({ value: i + 1, label: `+${i + 1}人` })),
              ]}
              onChange={(hostGuests) => update({ hostGuests })}
            />
          </Field>
          <Row gap={12} style={{ alignItems: "flex-start" }}>
            <View style={{ flex: 1 }}>
              <Field label="会場の予約" strongLabel>
                <Select
                  title="会場の予約"
                  value={draft.bookingStatus}
                  options={(Object.entries(BOOKING_STATUS_LABELS) as [BookingStatus, string][]).map(([value, label]) => ({
                    value,
                    label: value === "PENDING" && !canWaitToBook ? `${label}(開始24時間前を過ぎているため不可)` : label,
                    disabled: value === "PENDING" && !canWaitToBook,
                  }))}
                  onChange={(bookingStatus) => update({ bookingStatus })}
                />
              </Field>
            </View>
            <View style={{ flex: 1 }}>
              <Field label="コート番号(任意)" strongLabel>
                <Input maxLength={20} value={draft.courtNo} onChangeText={(courtNo) => update({ courtNo })} />
              </Field>
            </View>
          </Row>
          <Field label="持ち物・ルール(任意)" strongLabel>
            <Input multiline maxLength={1000} placeholder="例: 室内シューズ必須、ビブス2色" value={draft.notes} onChangeText={(notes) => update({ notes })} />
          </Field>

          {draft.bookingStatus === "PENDING" && startsAt && (
            <Alert tone="info">
              定員が埋まったらお知らせします。{formatDayTime(bookingDeadline(startsAt))}
              までに会場を予約して「予約完了」にしてください。過ぎると試合は自動で中止になり、参加者に通知されます(あなたの記録には残りません)。
            </Alert>
          )}
          {draft.placeMode === "pin" && <T muted>公園など予約のない場所は、利用ルール(ボール遊びの可否、団体利用の許可)をホストが確認してください。</T>}
          <T muted>試合の24時間前までに最少人数に届かないと、自動でキャンセルされます。</T>
        </>
      )}

      {step === 4 && (
        <>
          <Question>{"この内容で\n公開しますか？"}</Question>
          {coverSport && (
            <View style={{ height: 150 }}>
              <SportCover sport={coverSport} photo={form.cover?.preview} variant="card" />
            </View>
          )}
          <Card>
            <Facts
              gap={12}
              rows={[
                ["種目", coverSport?.name ?? ""],
                ["タイトル", draft.title.trim()],
                draft.tagline.trim() ? ["ひとこと", draft.tagline.trim()] : null,
                ["日時", startsAt ? formatGameTime(...gameTimes(draft)) : ""],
                ["場所", <Two key="place" main={draft.placeMode === "venue" ? venue?.name : draft.pin.note} sub={draft.placeMode === "venue" ? venue?.area : draft.pin.area} />],
                ["定員", <Two key="cap" main={`${draft.capacity}人(自分を含む)${draft.hostGuests > 0 && hostGuestLimit > 0 ? `・あなたの同行者+${Math.min(draft.hostGuests, hostGuestLimit)}人` : ""}`} sub={minPlayers ? `最少${minPlayers}人・24時間前に判定` : undefined} />],
                ["レベル", GAME_LEVEL_LABELS[draft.skillLevel]],
                ["参加費", draft.feeNote.trim() || "記載なし"],
                [
                  "参加方式",
                  <Two
                    key="policy"
                    main={JOIN_POLICY_LABELS[draft.joinPolicy]}
                    sub={
                      draft.maxGuests > 0 && guestLimit > 0
                        ? `同行者は1人につき${Math.min(draft.maxGuests, guestLimit)}人まで${draft.joinPolicy === "FREE" && draft.guestsNeedApproval ? "・同行者つきは承認制" : ""}`
                        : "同行者は受け付けない"
                    }
                  />,
                ],
                ["会場の予約", <Two key="booking" main={BOOKING_STATUS_LABELS[draft.bookingStatus]} sub={draft.courtNo.trim() ? `コート ${draft.courtNo.trim()}` : undefined} />],
                draft.notes.trim() ? ["持ち物・ルール", draft.notes.trim()] : null,
              ]}
            />
          </Card>
          <T muted>
            {practice
              ? "練習なので、公開しても誰にも見られません。直すときは右上の「戻る」を押してください。"
              : "公開するとすぐに募集が始まり、だれでも見られるようになります。直すときは右上の「戻る」を押してください。"}
          </T>
        </>
      )}
    </Screen>
  );
}

const Question = ({ children }: { children: string }) => <Text style={{ fontSize: 24, fontWeight: "900", lineHeight: 32, marginTop: 6, marginBottom: 2, color: C.text }}>{children}</Text>;

function Two({ main, sub }: { main?: ReactNode; sub?: ReactNode }) {
  return (
    <View style={{ alignItems: "flex-end" }}>
      <T style={{ fontSize: 14, textAlign: "right" }}>{main}</T>
      {sub ? (
        <T muted small style={{ textAlign: "right" }}>
          {sub}
        </T>
      ) : null}
    </View>
  );
}

/** Guests one player may bring at this capacity: every seat but the host's and their own. */
function guestLimitFor(capacity: number): number {
  return Math.max(0, capacity - 2);
}

/** The choices offered to the host: 1 to the limit at this capacity, at least 1 to 3 so a small game shows why. */
const guestChoices = (limit: number): number[] =>
  Array.from({ length: Math.max(3, limit) }, (_, i) => i + 1);

const gameTimes = (d: GameDraft): [string, string] => {
  const { starts_at, ends_at } = toGameTimes(d.date, d.startTime, d.endTime);
  return [starts_at, ends_at];
};

/** What is missing or out of range on a step, or null when the host can go on. */
function stepProblem(step: Step, d: GameDraft, areaLookup: AreaLookup | null): FormProblem | null {
  if (step === 1) return basicsProblem(d);
  if (step === 2) {
    const time = timeFieldsProblem(d);
    if (time) return time;
    if (d.placeMode === "venue") return d.venueId ? null : { field: "game-venue", message: "会場を選んでください。" };
    if (!d.pin.lat) return { field: "game-pin", message: "地図で場所を選ぶか、「現在地」を押してください。" };
    if (!d.pin.note.trim()) return { field: "game-place-note", message: "場所の説明を入力してください。" };
    if (d.pin.area) return null;
    return { field: "game-pin", message: areaLookup === "checking" ? "エリアを確認しています。少し待ってから進んでください。" : AREA_PROBLEM[areaLookup === "none" ? "none" : "failed"] };
  }
  return step === 3 ? rosterProblem(d) : null;
}

const AREA_PROBLEM = {
  none: "この場所の市町村がわかりません。陸の上にピンを置き直してください。",
  failed: "エリアを確認できませんでした。通信状況を確かめて、もう一度お試しください。",
} as const;

/** The town the pin is in, decided by where it is. The host never picks it. */
function PinArea({ area, lookup, onRetry }: { area: string; lookup: AreaLookup | null; onRetry: () => void }) {
  return (
    <Row style={{ minHeight: 44, paddingHorizontal: 12, borderRadius: R.control, backgroundColor: C.surfaceSoft }}>
      <T muted small>
        エリア
      </T>
      {area ? (
        <T strong style={{ flex: 1 }}>
          {area}
        </T>
      ) : lookup === "checking" ? (
        <T muted style={{ flex: 1 }}>
          確認中…
        </T>
      ) : (
        <T small color={C.danger} style={{ flex: 1 }}>
          {AREA_PROBLEM[lookup === "none" ? "none" : "failed"]}
        </T>
      )}
      {lookup === "failed" && <Btn2 small title="再試行" onPress={onRetry} />}
    </Row>
  );
}

/**
 * A message when the host already has a game at the chosen time, else null. When the
 * question cannot be asked (offline), the host goes on: the server checks again when
 * the game is posted.
 */
async function overlappingGame(d: GameDraft, setChecking: (checking: boolean) => void): Promise<string | null> {
  setChecking(true);
  try {
    const [mine] = await getOverlappingGames(...gameTimes(d));
    if (!mine) return null;
    return `この時間帯には、すでに「${mine.title}」(${formatGameTime(mine.starts_at, mine.ends_at)})の予定があります。日時を変えてください。`;
  } catch {
    return null;
  } finally {
    setChecking(false);
  }
}
