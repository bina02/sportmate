import { useEffect, useRef, useState, type FormEvent } from "react";
import { gameFormErrorMessage, gameValidationError, photoErrorMessage } from "../api/errors";
import { Screen } from "../components/layout/Screen";
import { SportCover } from "../components/ui/SportCover";
import { GOOGLE_MAPS_API_KEY } from "../components/place/okinawa";
import { SportPicker } from "../components/game/SportPicker";
import { PlacePicker } from "../components/place/PlacePicker";
import { useGameForm } from "../hooks/useGameForm";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { BOOKING_STATUS_LABELS, GAME_LEVEL_LABELS } from "../labels";
import { usePhoneGate } from "../phone/PhoneVerification";
import { ACCEPTED_IMAGE_TYPES } from "../photoUpload";
import { BOOKING_DEADLINE_BEFORE_MS, bookingDeadline, endsNextDay, formatDayTime, gameTimeProblem, toGameTimes, todayInOkinawa } from "../time";
import type { BookingStatus, GameLevel } from "../types/api";

const STEPS = 3;

/** Post a game in three steps: what, when and where, then who can join. */
export function GameCreatePage() {
  const { sports, areas } = useReferenceData();
  const form = useGameForm(sports);
  const { requireVerifiedPhone } = usePhoneGate();
  const { draft } = form;
  const [step, setStep] = useState<1 | 2 | 3>(1);
  // A problem with the date and time, shown on step 2 next to the times.
  const [timeError, setTimeError] = useState<string | null>(null);
  const errorRef = useRef<HTMLParagraphElement>(null);

  const update: typeof form.update = (changes) => {
    setTimeError(null);
    form.update(changes);
  };

  useEffect(() => {
    if (step === 2 && timeError) errorRef.current?.scrollIntoView({ block: "center" });
  }, [step, timeError]);

  const go = (to: 1 | 2 | 3) => {
    setStep(to);
    window.scrollTo(0, 0);
  };
  const backToTimes = (message: string) => {
    setTimeError(message);
    go(2);
  };

  const next = (e: FormEvent) => {
    e.preventDefault();
    if (step === 2) {
      const problem = gameTimeProblem(draft.date, draft.startTime, draft.endTime);
      if (problem) {
        setTimeError(problem);
        return;
      }
    }
    go(step === 1 ? 2 : 3);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    // The start may have passed while the host was filling in the rest.
    const problem = gameTimeProblem(draft.date, draft.startTime, draft.endTime);
    if (problem) {
      backToTimes(problem);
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
  // Same rule as the server: one player and their guests never take over half the roster.
  const guestLimit = guestLimitFor(Number(draft.capacity) || 0);
  const canWaitToBook = startsAt !== null && new Date(startsAt).getTime() - Date.now() > BOOKING_DEADLINE_BEFORE_MS;
  useEffect(() => {
    if (!canWaitToBook && draft.bookingStatus === "PENDING") form.update({ bookingStatus: "BOOKED" });
  }, [canWaitToBook, draft.bookingStatus, form]);

  const chosen = sports.find((s) => s.code === draft.sport);
  const coverSport = draft.sport ? { code: draft.sport, name: draft.sport === OTHER_SPORT ? draft.sportName || "その他" : chosen?.name ?? "" } : null;

  const header = (
    <div className="steps-bar" aria-label={`${step} / ${STEPS}`}>
      {Array.from({ length: STEPS }, (_, i) => (
        <i key={i} className={i < step ? "on" : ""} />
      ))}
    </div>
  );

  return (
    <Screen title="試合を作る" back={step === 1 ? true : undefined} below={header} actions={step > 1 ? (
      <button className="text-btn" onClick={() => go((step - 1) as 1 | 2)}>
        戻る
      </button>
    ) : undefined}>
      {step === 1 && (
        <form className="stack create-form" onSubmit={next}>
          <h2 className="step-question">どんな試合を<br />開きますか？</h2>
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
            autoComplete="off"
            placeholder="例: 週末フットサルしませんか"
            value={draft.title}
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>

          {coverSport && (
            <div className="field">
              カバー
              <SportCover sport={coverSport} photo={form.cover?.preview} variant="card" className="cover-preview" />
              <div className="row wrap">
                <label className={form.coverPicking.isPending ? "btn2 small disabled" : "btn2 small"}>
                  {form.coverPicking.isPending ? "読み込み中…" : form.cover ? "写真を変更" : "写真をアップロード"}
                  <input
                    type="file"
                    accept={ACCEPTED_IMAGE_TYPES}
                    className="visually-hidden"
                    disabled={form.coverPicking.isPending}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = ""; // choosing the same file again still fires
                      if (file) form.chooseCover(file);
                    }}
                  />
                </label>
                {form.cover && (
                  <button type="button" className="text-btn muted" onClick={form.clearCover}>
                    種目の写真に戻す
                  </button>
                )}
              </div>
              {form.coverPicking.isError && (
                <p className="alert error" role="alert">
                  {photoErrorMessage(form.coverPicking.error)}
                </p>
              )}
              <span className="hint">
                {form.cover
                  ? "公開するとアップロードされます。あとから試合ページで変更できます。"
                  : "アップロードしなければ、種目の写真(写真がない種目は種目名と色)がカバーになります。"}
              </span>
            </div>
          )}
          <button className="btn">次へ</button>
        </form>
      )}

      {step === 2 && (
        <form className="stack create-form" onSubmit={next}>
          <h2 className="step-question">いつ、どこで？</h2>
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
        {!timeError && endsNextDay(draft.startTime, draft.endTime) && (
          <span className="hint">終了は翌日の{draft.endTime}です(日をまたぐ試合)。</span>
        )}
        {timeError && (
          <p ref={errorRef} className="alert error" role="alert">
            {timeError}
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
          <button className="btn">次へ</button>
        </form>
      )}

      {step === 3 && (
        <form className="stack create-form" onSubmit={submit}>
          <h2 className="step-question">募集の条件</h2>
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
              onChange={(e) => update({ capacity: e.target.value })}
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
        <fieldset className="field">
          <legend>レベル</legend>
          <div className="segmented" role="radiogroup" aria-label="レベル">
            {(Object.keys(GAME_LEVEL_LABELS) as GameLevel[]).map((lv) => (
              <button
                type="button"
                key={lv}
                role="radio"
                aria-checked={draft.skillLevel === lv}
                onClick={() => update({ skillLevel: lv })}
              >
                {GAME_LEVEL_LABELS[lv]}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="field">
          参加費(任意)
          <input
            className="input"
            maxLength={100}
            placeholder="例: 1人500円(コート代の割り勘)"
            value={draft.feeNote}
            onChange={(e) => update({ feeNote: e.target.value })}
          />
        </label>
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
        </fieldset>
        <fieldset className="field">
          <legend>同行者(アプリ未登録の友達)</legend>
          <select
            className="select"
            aria-label="1人が連れてこられる同行者"
            value={Math.min(draft.maxGuests, guestLimit)}
            onChange={(e) => update({ maxGuests: Number(e.target.value) })}
          >
            <option value={0}>受け付けない</option>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n} disabled={n > guestLimit}>
                1人につき{n}人まで{n > guestLimit ? "(定員が少ないため不可)" : ""}
              </option>
            ))}
          </select>
          <span className="hint">
            同行者の分も席が埋まります。同行者が来なかったときは、連れてきた人の無断欠席として記録されます。
          </span>
          {draft.maxGuests > 0 && guestLimit > 0 && draft.joinPolicy === "FREE" && (
            <label className="check">
              <input
                type="checkbox"
                checked={draft.guestsNeedApproval}
                onChange={(e) => update({ guestsNeedApproval: e.target.checked })}
              />
              同行者つきの申し込みだけ承認制にする
            </label>
          )}
        </fieldset>
        <div className="fields-row">
          <label className="field">
            会場の予約
            <select
              className="select"
              value={draft.bookingStatus}
              onChange={(e) => update({ bookingStatus: e.target.value as BookingStatus })}
            >
              {Object.entries<string>(BOOKING_STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value} disabled={value === "PENDING" && !canWaitToBook}>
                  {value === "PENDING" && !canWaitToBook ? `${label}(開始24時間前を過ぎているため不可)` : label}
                </option>
              ))}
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

        {draft.bookingStatus === "PENDING" && startsAt && (
          <p className="alert info">
            定員が埋まったらお知らせします。{formatDayTime(bookingDeadline(startsAt))}までに会場を予約して「予約完了」にしてください。過ぎると試合は自動で中止になり、参加者に通知されます(あなたの記録には残りません)。
          </p>
        )}
        {draft.placeMode === "pin" && (
          <p className="muted">
            公園など予約のない場所は、利用ルール(ボール遊びの可否、団体利用の許可)をホストが確認してください。
          </p>
        )}
          <p className="muted">試合の24時間前までに最少人数に届かないと、自動でキャンセルされます。</p>
          {form.saving.isError && (
            <p className="alert error" role="alert">
              {gameFormErrorMessage(form.saving.error)}
            </p>
          )}
          <button className="btn" disabled={form.saving.isPending}>
            {form.saving.isPending ? "公開中…" : "確認して公開"}
          </button>
        </form>
      )}
    </Screen>
  );
}

/** Guests one player may bring at this capacity: up to 3, and never past half the roster. */
function guestLimitFor(capacity: number): number {
  return Math.max(0, Math.min(3, Math.floor(capacity / 2) - 1));
}
