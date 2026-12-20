import { router } from "expo-router";
import { useRef, useState } from "react";
import { Text, View, type ScrollViewInstance } from "react-native";
import { SportPicker } from "../../components/game/SportPicker";
import { CoachNote } from "../../components/practice/PracticeSpot";
import { signedIn } from "../../components/RequireAuth";
import { Steps } from "../../components/welcome/StepsBar";
import { OTHER_SPORT, useReferenceData } from "../../hooks/useReferenceData";
import { basicsProblem, fieldRef, rosterProblem, showField, timeFieldsProblem, type FormProblem } from "../../lib/gameFormCheck";
import { GAME_LEVEL_LABELS } from "../../lib/labels";
import { endsNextDay, gameTimeProblem, okinawaDate, todayInOkinawa } from "../../lib/time";
import { savePracticeGame, type PracticeGame } from "../../lib/tutorial";
import type { GameLevel, JoinPolicy } from "../../types/api";
import { DateTimeField } from "../../ui/DateTimeField";
import { Alert, Button, Field, Input, Radio, Row, Segmented, Select, T, Tag, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { SportCover } from "../../ui/SportCover";
import { C } from "../../ui/theme";

const STEPS = 3;
type Step = 1 | 2 | 3;

const COACH: Record<Step, string> = {
  1: "まずは自分で試合を作ってみましょう。本番と同じ画面です。練習なので、誰にも公開されません。",
  2: "日時と場所を決めます。本番では登録会場か、地図で公園やビーチを選べます。",
  3: "最後に人数と参加の条件です。承認制にすると、ホストが参加者を選べます。",
};

const LEVELS = (Object.keys(GAME_LEVEL_LABELS) as GameLevel[]).map((value) => ({ value, label: GAME_LEVEL_LABELS[value] }));

const Question = ({ children }: { children: string }) => (
  <Text style={{ fontSize: 24, fontWeight: "900", lineHeight: 32, marginTop: 6, marginBottom: 2, color: C.text }}>{children}</Text>
);

/**
 * Step 1 of the practice: post a game on the same three steps as 試合を作る.
 * Nothing is sent; the game is kept on this device to show it back.
 */
export default signedIn(function PracticeCreateScreen() {
  const { sports, areas } = useReferenceData();
  const [step, setStep] = useState<Step>(1);
  const [sport, setSport] = useState("");
  const [sportName, setSportName] = useState("");
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(okinawaDate(1));
  const [startTime, setStartTime] = useState("19:00");
  const [endTime, setEndTime] = useState("21:00");
  const [place, setPlace] = useState("");
  const [area, setArea] = useState("");
  const [capacity, setCapacity] = useState("10");
  const [skillLevel, setSkillLevel] = useState<GameLevel>("ANY");
  const [joinPolicy, setJoinPolicy] = useState<JoinPolicy>("FREE");
  const [timeError, setTimeError] = useState<string | null>(null);
  // Something missing on the step shown, said above its button.
  const [formError, setFormError] = useState<string | null>(null);
  const scroll = useRef<ScrollViewInstance>(null);

  const chosen = sports.find((s) => s.code === sport);
  const name = sport === OTHER_SPORT ? sportName || "その他" : (chosen?.name ?? "");

  const go = (to: Step) => {
    setFormError(null);
    setStep(to);
    scroll.current?.scrollTo({ y: 0, animated: false });
  };

  const stepProblem = (): FormProblem | null => {
    if (step === 1) return basicsProblem({ sport, sportName, title });
    if (step === 3) return rosterProblem({ capacity });
    const time = timeFieldsProblem({ date, startTime, endTime });
    if (time) return time;
    if (!place.trim()) return { field: "game-place-note", message: "場所を入力してください。" };
    return areas.length > 0 && !area ? { field: "game-area", message: "エリアを選んでください。" } : null;
  };
  /** True when the step is complete; otherwise says what is missing. */
  const complete = () => {
    const missing = stepProblem();
    setFormError(missing?.message ?? null);
    if (missing) showField(missing);
    return !missing;
  };

  const next = () => {
    // On step 2 the date and time come first, in the order of the fields on screen.
    const problem = step === 2 && !timeFieldsProblem({ date, startTime, endTime }) ? gameTimeProblem(date, startTime, endTime) : null;
    if (problem) {
      setFormError(null);
      setTimeError(problem);
      return;
    }
    if (!complete()) return;
    go(step === 1 ? 2 : 3);
  };

  const publish = () => {
    if (!complete()) return;
    const problem = gameTimeProblem(date, startTime, endTime);
    if (problem) {
      setTimeError(problem);
      go(2);
      return;
    }
    const game: PracticeGame = {
      sport: { code: sport, name },
      title: title.trim(),
      date,
      startTime,
      endTime,
      place: place.trim(),
      area,
      capacity: Number(capacity),
      skillLevel,
      joinPolicy,
    };
    savePracticeGame(game);
    router.replace("/practice/mine");
  };

  const footer = (
    <>
      {formError && <Alert>{formError}</Alert>}
      <Button title={step === 3 ? "公開する(練習)" : "次へ"} onPress={step === 3 ? publish : next} />
    </>
  );
  const changeTime = (set: (v: string) => void) => (v: string) => {
    setTimeError(null);
    set(v);
  };

  return (
    <Screen
      title={
        <Row gap={8}>
          <Text style={{ color: C.text, fontSize: 17, fontWeight: "700" }}>試合を作る</Text>
          <Tag tone="practice">練習</Tag>
        </Row>
      }
      back={step === 1 ? "/" : undefined}
      below={<Steps total={STEPS} current={step} />}
      actions={step > 1 ? <TextBtn title="戻る" onPress={() => go((step - 1) as Step)} /> : undefined}
      footer={footer}
      scrollRef={scroll}
      bodyStyle={{ gap: 16 }}
    >
      <CoachNote>{COACH[step]}</CoachNote>

      {step === 1 && (
        <>
          <Question>{"どんな試合を\n開きますか？"}</Question>
          <Field label="種目" strongLabel>
            <SportPicker
              sports={sports}
              value={sport}
              customName={sportName}
              onSelect={(code, custom) => {
                setFormError(null);
                setSport(code);
                setSportName(custom ?? "");
                const picked = sports.find((s) => s.code === code);
                if (picked) setCapacity(String(picked.default_capacity));
              }}
            />
          </Field>
          <Field label="タイトル" strongLabel>
            <Input
              ref={fieldRef("game-title")}
              maxLength={60}
              autoComplete="off"
              placeholder={name ? `例: 週末${name}しませんか` : "例: 週末フットサルしませんか"}
              value={title}
              onChangeText={setTitle}
            />
          </Field>
          {sport !== "" && (
            <Field label="カバー" strongLabel hint="本番では自分の写真もアップロードできます。">
              <View style={{ height: 150 }}>
                <SportCover sport={{ code: sport, name }} variant="card" />
              </View>
            </Field>
          )}
        </>
      )}

      {step === 2 && (
        <>
          <Question>いつ、どこで？</Question>
          <Field label="日付" strongLabel>
            <DateTimeField mode="date" value={date} min={todayInOkinawa()} onChange={changeTime(setDate)} />
          </Field>
          <Row gap={12} style={{ alignItems: "flex-start" }}>
            <View style={{ flex: 1 }}>
              <Field label="開始" strongLabel>
                <DateTimeField mode="time" minuteInterval={5} value={startTime} onChange={changeTime(setStartTime)} />
              </Field>
            </View>
            <View style={{ flex: 1 }}>
              <Field label="終了" strongLabel>
                <DateTimeField mode="time" minuteInterval={5} value={endTime} onChange={changeTime(setEndTime)} />
              </Field>
            </View>
          </Row>
          {!timeError && endsNextDay(startTime, endTime) && (
            <T muted small>
              終了は翌日の{endTime}です(日をまたぐ試合)。
            </T>
          )}
          {timeError && <Alert>{timeError}</Alert>}
          <Field label="場所" strongLabel>
            <Input ref={fieldRef("game-place-note")} maxLength={200} placeholder="例: 北谷公園 北側のバスケコート" value={place} onChangeText={setPlace} />
          </Field>
          {areas.length > 0 && (
            <Field label="エリア" strongLabel>
              <Select title="エリア" placeholder="エリアを選択" value={area} options={areas.map((a) => ({ value: a, label: a }))} onChange={setArea} />
            </Field>
          )}
        </>
      )}

      {step === 3 && (
        <>
          <Question>募集の条件</Question>
          <Field label="定員(自分を含む)" strongLabel>
            <Input ref={fieldRef("game-capacity")} keyboardType="number-pad" maxLength={3} value={capacity} onChangeText={setCapacity} />
          </Field>
          <Field label="レベル" strongLabel>
            <Segmented options={LEVELS} value={skillLevel} onChange={setSkillLevel} />
          </Field>
          <Field label="参加方式" strongLabel>
            <Radio label="自由参加・申し込み順にすぐ確定" selected={joinPolicy === "FREE"} onPress={() => setJoinPolicy("FREE")} />
            <Radio label="承認制・ホストの承認で参加" selected={joinPolicy === "APPROVAL"} onPress={() => setJoinPolicy("APPROVAL")} />
          </Field>
          <T muted>本番では参加費や持ち物、会場の予約状況も書けます。</T>
        </>
      )}
    </Screen>
  );
});
