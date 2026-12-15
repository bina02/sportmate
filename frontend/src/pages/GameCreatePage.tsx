import { useEffect, useRef, useState, type FormEvent } from "react";
import { gameFormErrorMessage, gameValidationError } from "../api/errors";
import { Screen } from "../components/layout/Screen";
import { GOOGLE_MAPS_API_KEY } from "../components/place/okinawa";
import { SportPicker } from "../components/game/SportPicker";
import { PlacePicker } from "../components/place/PlacePicker";
import { Avatar } from "../components/ui/Avatar";
import { useGameForm } from "../hooks/useGameForm";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { BOOKING_STATUS_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import { usePhoneGate } from "../phone/PhoneVerification";
import { gameTimeProblem, todayInOkinawa } from "../time";
import type { BookingStatus, SkillLevel } from "../types/api";

function options<T extends string>(labels: Record<T, string>) {
  return Object.entries<string>(labels).map(([value, label]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}

/** Post a game in two steps: the game itself, then the friends already coming. */
export function GameCreatePage() {
  const { sports, areas } = useReferenceData();
  const form = useGameForm(sports);
  const { requireVerifiedPhone } = usePhoneGate();
  const { draft } = form;
  const [step, setStep] = useState<1 | 2>(1);
  // A problem with the basic info, shown on step 1 next to the times.
  const [stepOneError, setStepOneError] = useState<string | null>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);

  const update: typeof form.update = (changes) => {
    setStepOneError(null);
    form.update(changes);
  };

  // Back on step 1 with a problem: bring it into view.
  useEffect(() => {
    if (step === 1 && stepOneError) errorRef.current?.scrollIntoView({ block: "center" });
  }, [step, stepOneError]);

  const backToStepOne = (message: string) => {
    setStepOneError(message);
    setStep(1);
  };

  const next = (e: FormEvent) => {
    e.preventDefault();
    const problem = gameTimeProblem(draft.date, draft.startTime, draft.endTime);
    if (problem) {
      setStepOneError(problem);
      return;
    }
    setStep(2);
    window.scrollTo(0, 0);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    // The start may have passed while the host was choosing friends.
    const problem = gameTimeProblem(draft.date, draft.startTime, draft.endTime);
    if (problem) {
      backToStepOne(problem);
      return;
    }
    requireVerifiedPhone(() =>
      form.submit((error) => {
        const invalid = gameValidationError(error);
        if (invalid?.step === 1) {
          form.saving.reset();
          backToStepOne(invalid.message);
        }
      }),
    );
  };

  if (step === 2) {
    const capacity = Number(draft.capacity);
    const seated = 1 + draft.memberIds.length;
    return (
      <Screen
        title="試合作成"
        back
        actions={<span className="muted step">2/2</span>}
        footer={
          <form onSubmit={submit} className="stack">
            {form.saving.isError && (
              <p className="alert error" role="alert">
                {gameFormErrorMessage(form.saving.error)}
              </p>
            )}
            <button className="btn" disabled={form.saving.isPending}>
              {form.saving.isPending ? "作成中…" : "試合を作成"}
            </button>
          </form>
        }
      >
        <button className="text-btn self-start" onClick={() => setStep(1)}>
          ← 基本情報に戻る
        </button>
        <h2 className="section-title">すでに一緒に行くと決まっている人</h2>
        <p className="muted">
          フレンドから選ぶと、作成と同時に枠を確保し、本人が30分以内に参加を確認すると確定します。募集のため、最低1枠は空けておく必要があります(最大{form.maxMembers}人)。
        </p>
        {form.friends.length === 0 ? (
          <p className="card soft muted">フレンドがまだいません。プロフィールの「友達」から追加できます。</p>
        ) : (
          <div className="stack tight">
            {form.friends.map((f) => {
              const checked = draft.memberIds.includes(f.id);
              return (
                <label key={f.id} className="check">
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!checked && draft.memberIds.length >= form.maxMembers}
                    onChange={() => form.toggleMember(f.id)}
                  />
                  <Avatar person={f} />
                  <span className="grow">{f.nickname}</span>
                </label>
              );
            })}
          </div>
        )}
        <div className="card accent">
          <div className="card-title">
            {capacity}人中{seated}人確定(自分含む)・{Math.max(0, capacity - seated)}人募集
          </div>
        </div>
        {draft.placeMode === "pin" && (
          <p className="muted">
            公園など予約のない場所は、利用ルール(ボール遊びの可否、団体利用の許可)をホストが確認してください。
          </p>
        )}
      </Screen>
    );
  }

  return (
    <Screen title="試合作成" back actions={<span className="muted step">1/2</span>}>
      <form className="stack create-form" onSubmit={next}>
        <fieldset className="field">
          <legend>種目</legend>
          <SportPicker sports={sports} value={draft.sport} customName={draft.sportName} onSelect={form.setSport} />
          {/* Keeps the browser's required check on the sport (and its name for その他). */}
          <input
            className="visually-hidden"
            tabIndex={-1}
            aria-hidden="true"
            required
            value={draft.sport === OTHER_SPORT ? draft.sportName : draft.sport}
            onChange={() => {}}
          />
        </fieldset>

        <label className="field">
          タイトル
          <input
            className="input"
            required
            maxLength={60}
            placeholder="例: 週末フットサルしませんか"
            value={draft.title}
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>

        <label className="field">
          日付
          <input
            className="input"
            required
            type="date"
            min={todayInOkinawa()}
            value={draft.date}
            onChange={(e) => update({ date: e.target.value })}
          />
        </label>
        <div className="fields-row">
          <label className="field">
            開始
            <input className="input" required type="time" value={draft.startTime} onChange={(e) => update({ startTime: e.target.value })} />
          </label>
          <label className="field">
            終了
            <input className="input" required type="time" value={draft.endTime} onChange={(e) => update({ endTime: e.target.value })} />
          </label>
        </div>
        {stepOneError && (
          <p ref={errorRef} className="alert error" role="alert">
            {stepOneError}
          </p>
        )}

        <fieldset className="field">
          <legend>場所</legend>
          <div className="row wrap">
            <button type="button" className="chip" aria-pressed={draft.placeMode === "venue"} onClick={() => update({ placeMode: "venue" })}>
              登録会場から選ぶ
            </button>
            <button type="button" className="chip" aria-pressed={draft.placeMode === "pin"} onClick={() => update({ placeMode: "pin" })}>
              公園・ビーチなど
            </button>
          </div>
          {draft.placeMode === "venue" ? (
            <select
              className="select"
              aria-label="会場"
              required
              value={draft.venueId}
              onChange={(e) => update({ venueId: e.target.value })}
            >
              <option value="">{draft.sport ? "会場を選択" : "先に種目を選んでください"}</option>
              {form.venues.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                  {v.area ? `(${v.area})` : ""}
                </option>
              ))}
            </select>
          ) : (
            <div className="stack">
              <PlacePicker
                value={draft.pin.lat ? { lat: Number(draft.pin.lat), lng: Number(draft.pin.lng) } : null}
                areas={areas}
                onPick={form.pickPlace}
                onUseCurrentPosition={form.pinCurrentPosition}
                locating={form.locating}
              />
              {/* Keeps the browser's required check on the pin. */}
              <input className="visually-hidden" tabIndex={-1} aria-hidden="true" required value={draft.pin.lat} onChange={() => {}} />
              <input
                className="input"
                aria-label="場所の説明"
                required
                maxLength={200}
                placeholder="例: 北谷公園 北側のバスケコート"
                value={draft.pin.note}
                onChange={(e) => update({ pin: { ...draft.pin, note: e.target.value } })}
              />
              <select
                className="select"
                aria-label="エリア"
                required
                value={draft.pin.area}
                onChange={(e) => update({ pin: { ...draft.pin, area: e.target.value } })}
              >
                <option value="">エリアを選択</option>
                {areas.map((a) => (
                  <option key={a}>{a}</option>
                ))}
              </select>
              {GOOGLE_MAPS_API_KEY && (
                <span className="hint">場所の説明とエリアは、地図で選んだ場所から自動で入ります。必要なら書き換えてください。</span>
              )}
            </div>
          )}
        </fieldset>

        <div className="fields-row">
          <label className="field">
            定員(自分を含む)
            <input
              className="input"
              required
              type="number"
              inputMode="numeric"
              min={2}
              max={100}
              value={draft.capacity}
              onChange={(e) => update({ capacity: e.target.value, memberIds: [] })}
            />
          </label>
          <label className="field">
            最少人数
            <input
              className="input"
              type="number"
              inputMode="numeric"
              min={2}
              max={draft.capacity || 100}
              placeholder={form.sportMinimum ? String(Math.min(form.sportMinimum, Number(draft.capacity) || form.sportMinimum)) : ""}
              value={draft.minPlayers}
              onChange={(e) => update({ minPlayers: e.target.value })}
            />
          </label>
        </div>

        <div className="fields-row">
          <label className="field">
            レベル
            <select className="select" value={draft.skillLevel} onChange={(e) => update({ skillLevel: e.target.value as SkillLevel })}>
              {options(SKILL_LEVEL_LABELS)}
            </select>
          </label>
          <label className="field">
            参加費(任意)
            <input
              className="input"
              maxLength={100}
              placeholder="例: 1人1,000円"
              value={draft.feeNote}
              onChange={(e) => update({ feeNote: e.target.value })}
            />
          </label>
        </div>

        <fieldset className="field">
          <legend>参加方式</legend>
          <label className="check">
            <input type="radio" name="joinPolicy" checked={draft.joinPolicy === "FREE"} onChange={() => update({ joinPolicy: "FREE" })} />
            自由参加・申し込み順にすぐ確定
          </label>
          <label className="check">
            <input
              type="radio"
              name="joinPolicy"
              checked={draft.joinPolicy === "APPROVAL"}
              onChange={() => update({ joinPolicy: "APPROVAL" })}
            />
            承認制・ホストの承認で参加
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={draft.allowCompanions}
              onChange={(e) => update({ allowCompanions: e.target.checked })}
            />
            友達と一緒の申し込みを受け付ける
          </label>
          <p className="muted">
            {draft.allowCompanions
              ? `1組の人数は定員の半分まで${companionLimitNote(draft.capacity)}。`
              : "参加者は1人ずつ申し込みます。"}
          </p>
        </fieldset>

        <div className="fields-row">
          <label className="field">
            会場の予約
            <select
              className="select"
              value={draft.bookingStatus}
              onChange={(e) => update({ bookingStatus: e.target.value as BookingStatus })}
            >
              {options(BOOKING_STATUS_LABELS)}
            </select>
          </label>
          <label className="field">
            コート番号(任意)
            <input className="input" maxLength={20} value={draft.courtNo} onChange={(e) => update({ courtNo: e.target.value })} />
          </label>
        </div>

        <label className="field">
          持ち物・ルール(任意)
          <textarea
            className="textarea"
            maxLength={1000}
            rows={3}
            placeholder="例: 室内シューズ必須、ビブス2色"
            value={draft.notes}
            onChange={(e) => update({ notes: e.target.value })}
          />
        </label>

        <p className="muted">試合の24時間前までに最少人数に届かないと、自動でキャンセルされます。</p>
        <button className="btn">次へ・確定メンバー</button>
      </form>
    </Screen>
  );
}

/** "(この定員なら4人まで)" once a capacity is entered: the same rule as the API's group limit. */
function companionLimitNote(capacity: string): string {
  const n = Number(capacity);
  if (!Number.isInteger(n) || n < 2) return "(最大4人)";
  return `(この定員なら${Math.max(1, Math.min(4, Math.floor(n / 2)))}人まで)`;
}
