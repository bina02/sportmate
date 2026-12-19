import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { SportPicker } from "../components/game/SportPicker";
import { Screen } from "../components/layout/Screen";
import { CoachNote } from "../components/practice/PracticeGameView";
import { SportCover } from "../components/ui/SportCover";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { basicsProblem, rosterProblem, showField, timeFieldsProblem, type FormProblem } from "../gameFormCheck";
import { GAME_LEVEL_LABELS } from "../labels";
import { endsNextDay, gameTimeProblem, okinawaDate, todayInOkinawa } from "../time";
import { savePracticeGame, type PracticeGame } from "../tutorial";
import type { GameLevel, JoinPolicy } from "../types/api";

const STEPS = 3;

const COACH: Record<1 | 2 | 3, string> = {
  1: "まずは自分で試合を作ってみましょう。本番と同じ画面です。練習なので、誰にも公開されません。",
  2: "日時と場所を決めます。本番では登録会場か、地図で公園やビーチを選べます。",
  3: "最後に人数と参加の条件です。承認制にすると、ホストが参加者を選べます。",
};

/**
 * Step 1 of the practice: post a game on the same three steps as 試合を作る.
 * Nothing is sent; the game is kept on this device to show it back.
 */
export function PracticeCreatePage() {
  const navigate = useNavigate();
  const { sports, areas } = useReferenceData();
  const [step, setStep] = useState<1 | 2 | 3>(1);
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
  // Something missing on the step shown, said above its button (the forms check
  // themselves, like the real one, so no browser bubble appears).
  const [formError, setFormError] = useState<string | null>(null);

  const chosen = sports.find((s) => s.code === sport);
  const name = sport === OTHER_SPORT ? sportName || "その他" : chosen?.name ?? "";

  const go = (to: 1 | 2 | 3) => {
    setFormError(null);
    setStep(to);
    window.scrollTo(0, 0);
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

  const next = (e: FormEvent) => {
    e.preventDefault();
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

  const publish = (e: FormEvent) => {
    e.preventDefault();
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
    navigate("/practice/mine", { replace: true });
  };

  const header = (
    <div className="steps-bar" aria-label={`${step} / ${STEPS}`}>
      {Array.from({ length: STEPS }, (_, i) => (
        <i key={i} className={i < step ? "on" : ""} />
      ))}
    </div>
  );

  return (
    <Screen
      title={
        <span className="row">
          試合を作る<span className="tag practice-badge">練習</span>
        </span>
      }
      back={step === 1 ? "/" : undefined}
      below={header}
      actions={
        step > 1 ? (
          <button className="text-btn" onClick={() => go((step - 1) as 1 | 2)}>
            戻る
          </button>
        ) : undefined
      }
    >
      <CoachNote>{COACH[step]}</CoachNote>

      {step === 1 && (
        <form className="stack create-form" noValidate onSubmit={next}>
          <h2 className="step-question">
            どんな試合を
            <br />
            開きますか？
          </h2>
          <fieldset className="field" id="game-sport" tabIndex={-1}>
            <legend>種目</legend>
            <SportPicker
              sports={sports}
              value={sport}
              customName={sportName}
              onSelect={(code, custom) => {
                setSport(code);
                setSportName(custom ?? "");
                const picked = sports.find((s) => s.code === code);
                if (picked) setCapacity(String(picked.default_capacity));
              }}
            />
          </fieldset>
          <label className="field">
            タイトル
            <input
              id="game-title"
              className="input"
              maxLength={60}
              autoComplete="off"
              placeholder={name ? `例: 週末${name}しませんか` : "例: 週末フットサルしませんか"}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          {sport && (
            <div className="field">
              カバー
              <SportCover sport={{ code: sport, name }} variant="card" className="cover-preview" />
              <span className="hint">本番では自分の写真もアップロードできます。</span>
            </div>
          )}
          {formError && (
            <p className="alert error" role="alert">
              {formError}
            </p>
          )}
          <button className="btn">次へ</button>
        </form>
      )}

      {step === 2 && (
        <form className="stack create-form" noValidate onSubmit={next}>
          <h2 className="step-question">いつ、どこで？</h2>
          <label className="field">
            日付
            <input
              id="game-date"
              className="input"
              type="date"
              min={todayInOkinawa()}
              value={date}
              onChange={(e) => {
                setTimeError(null);
                setDate(e.target.value);
              }}
            />
          </label>
          <div className="fields-row">
            <label className="field">
              開始
              <input
                id="game-start"
                className="input"
                type="time"
                value={startTime}
                onChange={(e) => {
                  setTimeError(null);
                  setStartTime(e.target.value);
                }}
              />
            </label>
            <label className="field">
              終了
              <input
                id="game-end"
                className="input"
                type="time"
                value={endTime}
                onChange={(e) => {
                  setTimeError(null);
                  setEndTime(e.target.value);
                }}
              />
            </label>
          </div>
          {!timeError && endsNextDay(startTime, endTime) && <span className="hint">終了は翌日の{endTime}です(日をまたぐ試合)。</span>}
          {timeError && (
            <p className="alert error" role="alert">
              {timeError}
            </p>
          )}
          <label className="field">
            場所
            <input
              id="game-place-note"
              className="input"
              maxLength={200}
              placeholder="例: 北谷公園 北側のバスケコート"
              value={place}
              onChange={(e) => setPlace(e.target.value)}
            />
          </label>
          {areas.length > 0 && (
            <label className="field">
              エリア
              <select id="game-area" className="select" value={area} onChange={(e) => setArea(e.target.value)}>
                <option value="">エリアを選択</option>
                {areas.map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
            </label>
          )}
          {formError && (
            <p className="alert error" role="alert">
              {formError}
            </p>
          )}
          <button className="btn">次へ</button>
        </form>
      )}

      {step === 3 && (
        <form className="stack create-form" noValidate onSubmit={publish}>
          <h2 className="step-question">募集の条件</h2>
          <label className="field">
            定員(自分を含む)
            <input
              id="game-capacity"
              className="input"
              type="number"
              inputMode="numeric"
              min={2}
              max={100}
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
            />
          </label>
          <fieldset className="field">
            <legend>レベル</legend>
            <div className="segmented" role="radiogroup" aria-label="レベル">
              {(Object.keys(GAME_LEVEL_LABELS) as GameLevel[]).map((lv) => (
                <button type="button" key={lv} role="radio" aria-checked={skillLevel === lv} onClick={() => setSkillLevel(lv)}>
                  {GAME_LEVEL_LABELS[lv]}
                </button>
              ))}
            </div>
          </fieldset>
          <fieldset className="field">
            <legend>参加方式</legend>
            <label className="check">
              <input type="radio" name="joinPolicy" checked={joinPolicy === "FREE"} onChange={() => setJoinPolicy("FREE")} />
              自由参加・申し込み順にすぐ確定
            </label>
            <label className="check">
              <input type="radio" name="joinPolicy" checked={joinPolicy === "APPROVAL"} onChange={() => setJoinPolicy("APPROVAL")} />
              承認制・ホストの承認で参加
            </label>
          </fieldset>
          <p className="muted">本番では参加費や持ち物、会場の予約状況も書けます。</p>
          {formError && (
            <p className="alert error" role="alert">
              {formError}
            </p>
          )}
          <button className="btn">公開する(練習)</button>
        </form>
      )}
    </Screen>
  );
}
