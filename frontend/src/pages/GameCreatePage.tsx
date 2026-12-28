import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { gameFormErrorMessage, gameValidationError, photoErrorMessage } from "../api/errors";
import { getOverlappingGames } from "../api/participations";
import { Screen } from "../components/layout/Screen";
import { SportCover } from "../components/ui/SportCover";
import { GOOGLE_MAPS_API_KEY } from "../components/place/okinawa";
import { SportPicker } from "../components/game/SportPicker";
import { CoachNote } from "../components/practice/PracticeGameView";
import { PlacePicker, VenueMap } from "../components/place/PlacePicker";
import { basicsProblem, rosterProblem, showField, timeFieldsProblem, type FormProblem } from "../gameFormCheck";
import { TAGLINE_MAX, useGameForm, type AreaLookup, type GameDraft } from "../hooks/useGameForm";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { BOOKING_STATUS_LABELS, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../labels";
import { usePhoneGate } from "../phone/PhoneVerification";
import { ACCEPTED_IMAGE_TYPES } from "../photoUpload";
import { BOOKING_DEADLINE_BEFORE_MS, bookingDeadline, endsNextDay, formatDayTime, formatGameTime, gameTimeProblem, okinawaDate, toGameTimes, todayInOkinawa } from "../time";
import { savePracticeGame } from "../tutorial";
import type { BookingStatus, GameLevel } from "../types/api";

// Three steps to fill in, then one to read it all back before it goes public.
const STEPS = 4;
type Step = 1 | 2 | 3 | 4;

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
export function GameCreatePage({ practice = false }: { practice?: boolean } = {}) {
  const navigate = useNavigate();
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
  const errorRef = useRef<HTMLParagraphElement>(null);

  const update: typeof form.update = (changes) => {
    setTimeError(null);
    setFormError(null);
    form.update(changes);
  };

  useEffect(() => {
    if (step === 2 && timeError) errorRef.current?.scrollIntoView({ block: "center" });
  }, [step, timeError]);

  const go = (to: Step) => {
    setFormError(null);
    setStep(to);
    window.scrollTo(0, 0);
  };
  const backToTimes = (message: string) => {
    setTimeError(message);
    go(2);
  };

  const next = async (e: FormEvent) => {
    e.preventDefault();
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
      // The host's own games: said here, where the time is chosen, instead of only
      // when the finished form is refused.
      const clash = await overlappingGame(draft, setChecking);
      if (clash) {
        setTimeError(clash);
        return;
      }
    }
    go((step + 1) as Step);
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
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
      navigate("/practice/mine", { replace: true });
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
  const canWaitToBook = startsAt !== null && new Date(startsAt).getTime() - Date.now() > BOOKING_DEADLINE_BEFORE_MS;
  useEffect(() => {
    if (!canWaitToBook && draft.bookingStatus === "PENDING") form.update({ bookingStatus: "BOOKED" });
  }, [canWaitToBook, draft.bookingStatus, form]);

  const chosen = sports.find((s) => s.code === draft.sport);
  const coverSport = draft.sport ? { code: draft.sport, name: draft.sport === OTHER_SPORT ? draft.sportName || "その他" : chosen?.name ?? "" } : null;

  const venue = form.venues.find((v) => String(v.id) === draft.venueId);
  const minPlayers = draft.minPlayers || (form.sportMinimum ? String(Math.min(form.sportMinimum, Number(draft.capacity) || form.sportMinimum)) : "");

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
        practice ? (
          <span className="row">
            試合を作る<span className="tag practice-badge">練習</span>
          </span>
        ) : (
          "試合を作る"
        )
      }
      back={step === 1 ? (practice ? "/" : true) : undefined}
      below={header}
      actions={step > 1 ? (
      <button className="text-btn" onClick={() => go((step - 1) as Step)}>
        戻る
      </button>
    ) : undefined}>
      {practice && <CoachNote>{COACH[step]}</CoachNote>}
      {step === 1 && (
        <form className="stack create-form" noValidate onSubmit={next}>
          <h2 className="step-question">どんな試合を<br />開きますか？</h2>
        <fieldset className="field" id="game-sport" tabIndex={-1}>
          <legend>種目</legend>
          <SportPicker
            sports={sports}
            value={draft.sport}
            customName={draft.sportName}
            onSelect={(code, name) => {
              setFormError(null);
              form.setSport(code, name);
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
            placeholder="例: 週末フットサルしませんか"
            value={draft.title}
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>

        <label className="field">
          <span className="field-head">
            ひとこと<small>任意・{draft.tagline.length} / {TAGLINE_MAX}</small>
          </span>
          <input
            className="input"
            maxLength={TAGLINE_MAX}
            autoComplete="off"
            placeholder="例: 初心者歓迎！終わったらご飯行きましょう"
            value={draft.tagline}
            onChange={(e) => update({ tagline: e.target.value })}
          />
          <span className="hint">一覧でタイトルの下に表示されます。持ち物やルールはあとの画面で書けます。</span>
        </label>

          {coverSport && (
            <div className="field">
              カバー
              <SportCover sport={coverSport} photo={form.cover?.preview} variant="card" className="cover-preview" />
              {!practice && (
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
              )}
              {form.coverPicking.isError && (
                <p className="alert error" role="alert">
                  {photoErrorMessage(form.coverPicking.error)}
                </p>
              )}
              <span className="hint">
                {practice
                  ? "本番では自分の写真もアップロードできます。"
                  : form.cover
                  ? "公開するとアップロードされます。あとから試合ページで変更できます。"
                  : "アップロードしなければ、種目の写真(写真がない種目は種目名と色)がカバーになります。"}
              </span>
            </div>
          )}
          <StepError message={formError} />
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
            value={draft.date}
            onChange={(e) => update({ date: e.target.value })}
          />
        </label>
        <div className="fields-row">
          <label className="field">
            開始
            <input id="game-start" className="input" type="time" value={draft.startTime} onChange={(e) => update({ startTime: e.target.value })} />
          </label>
          <label className="field">
            終了
            <input id="game-end" className="input" type="time" value={draft.endTime} onChange={(e) => update({ endTime: e.target.value })} />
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
            <div className="stack">
              <select
                id="game-venue"
                className="select"
                aria-label="会場"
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
              {venue?.lat && venue.lng && <VenueMap at={{ lat: Number(venue.lat), lng: Number(venue.lng) }} name={venue.name} />}
            </div>
          ) : (
            <div className="stack" id="game-pin" tabIndex={-1}>
              <PlacePicker
                value={draft.pin.lat ? { lat: Number(draft.pin.lat), lng: Number(draft.pin.lng) } : null}
                onPick={form.pickPlace}
                onUseCurrentPosition={form.pinCurrentPosition}
                locating={form.locating}
              />
              <input
                id="game-place-note"
                className="input"
                aria-label="場所の説明"
                maxLength={200}
                placeholder="例: 北谷公園 北側のバスケコート"
                value={draft.pin.note}
                onChange={(e) => update({ pin: { ...draft.pin, note: e.target.value } })}
              />
              {draft.pin.lat && <PinArea area={draft.pin.area} lookup={form.areaLookup} onRetry={form.retryArea} />}
              {GOOGLE_MAPS_API_KEY && (
                <span className="hint">場所の説明は、地図で選んだ場所から自動で入ります。必要なら書き換えてください。</span>
              )}
            </div>
          )}
        </fieldset>
          <StepError message={formError} />
          <button className="btn" disabled={checking}>
            {checking ? "予定を確認中…" : "次へ"}
          </button>
        </form>
      )}

      {step === 3 && (
        <form className="stack create-form" noValidate onSubmit={next}>
          <h2 className="step-question">募集の条件</h2>
        <div className="fields-row">
          <label className="field">
            定員(自分を含む)
            <input
              id="game-capacity"
              className="input"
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
              id="game-min-players"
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
            {guestChoices(guestLimit).map((n) => (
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
        <label className="field">
          あなた(ホスト)の同行者
          <select
            className="select"
            value={Math.min(draft.hostGuests, hostGuestLimit)}
            onChange={(e) => update({ hostGuests: Number(e.target.value) })}
          >
            <option value={0}>なし</option>
            {Array.from({ length: hostGuestLimit }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                +{n}人
              </option>
            ))}
          </select>
          <span className="hint">投稿した時点でその分の席が埋まります。あとから試合ページで増減できます。</span>
        </label>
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
          <StepError message={formError} />
          <button className="btn">内容を確認する</button>
        </form>
      )}

      {step === 4 && (
        <form className="stack create-form" noValidate onSubmit={submit}>
          <h2 className="step-question">この内容で<br />公開しますか？</h2>
          {coverSport && <SportCover sport={coverSport} photo={form.cover?.preview} variant="card" className="cover-preview" />}
          <div className="card">
            <dl className="facts review-facts">
              <Fact label="種目">{coverSport?.name}</Fact>
              <Fact label="タイトル">{draft.title.trim()}</Fact>
              {draft.tagline.trim() && <Fact label="ひとこと">{draft.tagline.trim()}</Fact>}
              <Fact label="日時">{startsAt && formatGameTime(...gameTimes(draft))}</Fact>
              <Fact label="場所">
                {draft.placeMode === "venue" ? venue?.name : draft.pin.note}
                <small>{draft.placeMode === "venue" ? venue?.area : draft.pin.area}</small>
              </Fact>
              <Fact label="定員">
                {draft.capacity}人(自分を含む)
                {draft.hostGuests > 0 && hostGuestLimit > 0 && (
                  <small>あなたの同行者 +{Math.min(draft.hostGuests, hostGuestLimit)}人</small>
                )}
                {minPlayers && <small>最少{minPlayers}人・24時間前に判定</small>}
              </Fact>
              <Fact label="レベル">{GAME_LEVEL_LABELS[draft.skillLevel]}</Fact>
              <Fact label="参加費">{draft.feeNote.trim() || "記載なし"}</Fact>
              <Fact label="参加方式">
                {JOIN_POLICY_LABELS[draft.joinPolicy]}
                <small>
                  {draft.maxGuests > 0 && guestLimit > 0
                    ? `同行者は1人につき${Math.min(draft.maxGuests, guestLimit)}人まで${draft.joinPolicy === "FREE" && draft.guestsNeedApproval ? "・同行者つきは承認制" : ""}`
                    : "同行者は受け付けない"}
                </small>
              </Fact>
              <Fact label="会場の予約">
                {BOOKING_STATUS_LABELS[draft.bookingStatus]}
                {draft.courtNo.trim() && <small>コート {draft.courtNo.trim()}</small>}
              </Fact>
              {draft.notes.trim() && (
                <Fact label="持ち物・ルール">
                  <span className="pre">{draft.notes.trim()}</span>
                </Fact>
              )}
            </dl>
          </div>
          <p className="muted">
            {practice
              ? "練習なので、公開しても誰にも見られません。直すときは右上の「戻る」を押してください。"
              : "公開するとすぐに募集が始まり、だれでも見られるようになります。直すときは右上の「戻る」を押してください。"}
          </p>
          {form.saving.isError && (
            <p className="alert error" role="alert">
              {gameFormErrorMessage(form.saving.error)}
            </p>
          )}
          <button className="btn" disabled={form.saving.isPending}>
            {form.saving.isPending ? "公開中…" : practice ? "この内容で公開する(練習)" : "この内容で公開する"}
          </button>
        </form>
      )}
    </Screen>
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
    if (!d.pin.lat) return { field: "game-pin", message: "地図で場所を選ぶか、「現在地を使う」を押してください。" };
    if (!d.pin.note.trim()) return { field: "game-place-note", message: "場所の説明を入力してください。" };
    if (d.pin.area) return null;
    return { field: "game-area", message: areaLookup === "checking" ? "エリアを確認しています。少し待ってから進んでください。" : AREA_PROBLEM[areaLookup === "none" ? "none" : "failed"] };
  }
  return step === 3 ? rosterProblem(d) : null;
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

const AREA_PROBLEM = {
  none: "この場所の市町村がわかりません。陸の上にピンを置き直してください。",
  failed: "エリアを確認できませんでした。通信状況を確かめて、もう一度お試しください。",
} as const;

/** The town the pin is in, decided by where it is. The host never picks it. */
function PinArea({ area, lookup, onRetry }: { area: string; lookup: AreaLookup | null; onRetry: () => void }) {
  return (
    <div id="game-area" className="place-area" tabIndex={-1} aria-live="polite">
      <span className="place-area-label">エリア</span>
      {area ? (
        <strong>{area}</strong>
      ) : lookup === "checking" ? (
        <span className="muted">確認中…</span>
      ) : (
        <span className="place-area-problem">{AREA_PROBLEM[lookup === "none" ? "none" : "failed"]}</span>
      )}
      {lookup === "failed" && (
        <button type="button" className="btn2 small" onClick={onRetry}>
          再試行
        </button>
      )}
    </div>
  );
}

function StepError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p className="alert error" role="alert">
      {message}
    </p>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
