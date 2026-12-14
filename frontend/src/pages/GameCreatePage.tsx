import type { FormEvent } from "react";
import { gameFormErrorMessage } from "../api/errors";
import { useGameForm, type PlaceMode } from "../hooks/useGameForm";
import { useReferenceData } from "../hooks/useReferenceData";
import { BOOKING_STATUS_LABELS, JOIN_POLICY_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import { todayInOkinawa } from "../time";
import type { BookingStatus, JoinPolicy, SkillLevel } from "../types/api";

function options<T extends string>(labels: Record<T, string>) {
  return Object.entries<string>(labels).map(([value, label]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}

export function GameCreatePage() {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSport, venues, sportMinimum, submit, saving } = useGameForm(sports);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submit();
  };

  return (
    <section className="card">
      <h2>試合を作る</h2>
      <form className="form" onSubmit={onSubmit}>
        <label>
          タイトル
          <input
            required
            maxLength={60}
            placeholder="例: 週末フットサルしませんか"
            value={draft.title}
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>
        <label>
          種目
          <select required value={draft.sport} onChange={(e) => setSport(e.target.value)}>
            <option value="">選択してください</option>
            {sports.map((s) => (
              <option key={s.code} value={s.code}>
                {s.name}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="group">
          <legend>場所</legend>
          <div className="segmented" role="radiogroup">
            {(["venue", "pin"] as PlaceMode[]).map((mode) => (
              <label key={mode} className={draft.placeMode === mode ? "active" : ""}>
                <input
                  type="radio"
                  name="placeMode"
                  checked={draft.placeMode === mode}
                  onChange={() => update({ placeMode: mode })}
                />
                {mode === "venue" ? "施設から選ぶ" : "公園・ビーチなど"}
              </label>
            ))}
          </div>
          {draft.placeMode === "venue" ? (
            <label>
              施設
              <select required value={draft.venueId} onChange={(e) => update({ venueId: e.target.value })}>
                <option value="">{draft.sport ? "選択してください" : "先に種目を選んでください"}</option>
                {venues.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                    {v.area ? `(${v.area})` : ""}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <>
              <label>
                場所の説明
                <input
                  required
                  maxLength={200}
                  placeholder="例: 北谷公園 北側のバスケコート"
                  value={draft.pin.note}
                  onChange={(e) => update({ pin: { ...draft.pin, note: e.target.value } })}
                />
              </label>
              <label>
                エリア
                <select
                  required
                  value={draft.pin.area}
                  onChange={(e) => update({ pin: { ...draft.pin, area: e.target.value } })}
                >
                  <option value="">選択してください</option>
                  {areas.map((a) => (
                    <option key={a}>{a}</option>
                  ))}
                </select>
              </label>
              <div className="row">
                <label>
                  緯度
                  <input
                    required
                    type="number"
                    step="0.000001"
                    min={24}
                    max={28}
                    placeholder="26.316"
                    value={draft.pin.lat}
                    onChange={(e) => update({ pin: { ...draft.pin, lat: e.target.value } })}
                  />
                </label>
                <label>
                  経度
                  <input
                    required
                    type="number"
                    step="0.000001"
                    min={122.9}
                    max={131.4}
                    placeholder="127.757"
                    value={draft.pin.lng}
                    onChange={(e) => update({ pin: { ...draft.pin, lng: e.target.value } })}
                  />
                </label>
              </div>
              <small>地図アプリで場所を長押しすると緯度・経度をコピーできます。</small>
              <p className="notice">公園などの利用ルール(ボール遊びの可否、団体利用の許可)はホストが事前に確認してください。</p>
            </>
          )}
        </fieldset>

        <div className="row">
          <label>
            日付
            <input
              required
              type="date"
              min={todayInOkinawa()}
              value={draft.date}
              onChange={(e) => update({ date: e.target.value })}
            />
          </label>
          <label>
            開始
            <input required type="time" value={draft.startTime} onChange={(e) => update({ startTime: e.target.value })} />
          </label>
          <label>
            終了
            <input required type="time" value={draft.endTime} onChange={(e) => update({ endTime: e.target.value })} />
          </label>
        </div>

        <div className="row">
          <label>
            定員(ホストを含む)
            <input
              required
              type="number"
              min={2}
              max={100}
              value={draft.capacity}
              onChange={(e) => update({ capacity: e.target.value })}
            />
          </label>
          <label>
            最少催行人数
            <input
              type="number"
              min={2}
              max={draft.capacity || 100}
              placeholder={sportMinimum ? String(Math.min(sportMinimum, Number(draft.capacity) || sportMinimum)) : ""}
              value={draft.minPlayers}
              onChange={(e) => update({ minPlayers: e.target.value })}
            />
          </label>
        </div>
        <small>開始24時間前に最少催行人数に届かない場合、試合は自動で中止になります。</small>

        <label>
          レベル
          <select value={draft.skillLevel} onChange={(e) => update({ skillLevel: e.target.value as SkillLevel })}>
            {options(SKILL_LEVEL_LABELS)}
          </select>
        </label>
        <label>
          参加方法
          <select value={draft.joinPolicy} onChange={(e) => update({ joinPolicy: e.target.value as JoinPolicy })}>
            {options(JOIN_POLICY_LABELS)}
          </select>
        </label>
        <div className="row">
          <label>
            施設の予約
            <select
              value={draft.bookingStatus}
              onChange={(e) => update({ bookingStatus: e.target.value as BookingStatus })}
            >
              {options(BOOKING_STATUS_LABELS)}
            </select>
          </label>
          <label>
            コート番号(任意)
            <input maxLength={20} value={draft.courtNo} onChange={(e) => update({ courtNo: e.target.value })} />
          </label>
        </div>
        <label>
          参加費(任意)
          <input
            maxLength={100}
            placeholder="例: 1人1,000円(現地払い)"
            value={draft.feeNote}
            onChange={(e) => update({ feeNote: e.target.value })}
          />
        </label>
        <label>
          持ち物・ルール(任意)
          <textarea
            maxLength={1000}
            rows={3}
            placeholder="例: 室内シューズ必須、ビブス2色"
            value={draft.notes}
            onChange={(e) => update({ notes: e.target.value })}
          />
        </label>

        {saving.isError && (
          <p className="error" role="alert">
            {gameFormErrorMessage(saving.error)}
          </p>
        )}
        <button className="primary" disabled={saving.isPending}>
          {saving.isPending ? "作成中…" : "試合を作成する"}
        </button>
      </form>
    </section>
  );
}
