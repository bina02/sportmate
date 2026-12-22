import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { editGame, type GameEdit } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import { TAGLINE_MAX } from "../../hooks/useGameForm";
import type { GameDetail } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/**
 * The host edits a posted game. Only what cannot hurt the players already in it: the
 * words, more seats and a lower minimum. The rest stays as posted (docs/games.md).
 */
export function EditGame({ game }: { game: GameDetail }) {
  const [editing, setEditing] = useState(false);
  return (
    <>
      <button className="btn2 small self-start" onClick={() => setEditing(true)}>
        試合内容を編集
      </button>
      {editing && <EditSheet game={game} onClose={() => setEditing(false)} />}
    </>
  );
}

function EditSheet({ game, onClose }: { game: GameDetail; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(game.title);
  const [tagline, setTagline] = useState(game.tagline ?? "");
  const [capacity, setCapacity] = useState(String(game.capacity));
  const [minPlayers, setMinPlayers] = useState(game.min_players ? String(game.min_players) : "");
  const [courtNo, setCourtNo] = useState(game.court_no ?? "");
  const [notes, setNotes] = useState(game.notes ?? "");
  const [problem, setProblem] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (changes: GameEdit) => editGame(game.id, changes),
    onSuccess: (updated) => {
      queryClient.setQueryData(gameKey(game.id), updated);
      onClose();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const seats = Number(capacity);
    const min = minPlayers ? Number(minPlayers) : null;
    if (!title.trim()) return setProblem("タイトルを入力してください。");
    if (!Number.isInteger(seats) || seats < game.capacity || seats > 100)
      return setProblem(`定員は${game.capacity}〜100人の間で、今より増やすことだけできます。`);
    if (min !== null && game.min_players && (!Number.isInteger(min) || min < 2 || min > game.min_players))
      return setProblem(`最少人数は2〜${game.min_players}人の間で、今より減らすことだけできます。`);
    if (min !== null && min > seats) return setProblem("最少人数は定員以下にしてください。");
    setProblem(null);
    const changes: GameEdit = {};
    if (title.trim() !== game.title) changes.title = title.trim();
    if (tagline.trim() !== (game.tagline ?? "")) changes.tagline = tagline.trim();
    if (courtNo.trim() !== (game.court_no ?? "")) changes.court_no = courtNo.trim();
    if (notes.trim() !== (game.notes ?? "")) changes.notes = notes.trim();
    if (seats !== game.capacity) changes.capacity = seats;
    if (min !== null && min !== game.min_players) changes.min_players = min;
    if (Object.keys(changes).length === 0) return onClose();
    save.mutate(changes);
  };

  return (
    <Sheet title="試合内容を編集" onClose={onClose}>
      <form className="stack" noValidate onSubmit={submit}>
        <p className="muted small">
          参加者が困らない変更だけできます。定員は増やすだけ、最少人数は減らすだけです。日時や場所を変えるときは、中止して新しく作り直してください。
        </p>
        <label className="field">
          タイトル
          <input className="input" maxLength={60} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="field">
          <span className="field-head">
            ひとこと<small>任意・{tagline.length} / {TAGLINE_MAX}</small>
          </span>
          <input className="input" maxLength={TAGLINE_MAX} value={tagline} onChange={(e) => setTagline(e.target.value)} />
        </label>
        <div className="fields-row">
          <label className="field">
            定員(増やすだけ)
            <input
              className="input"
              type="number"
              inputMode="numeric"
              min={game.capacity}
              max={100}
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
            />
          </label>
          {game.min_players && (
            <label className="field">
              最少人数(減らすだけ)
              <input
                className="input"
                type="number"
                inputMode="numeric"
                min={2}
                max={game.min_players}
                value={minPlayers}
                onChange={(e) => setMinPlayers(e.target.value)}
              />
            </label>
          )}
        </div>
        {Number(capacity) > game.capacity && (
          <span className="hint">増えた席は、キャンセル待ちの人から順に入ります。</span>
        )}
        <label className="field">
          コート番号(任意)
          <input className="input" maxLength={20} value={courtNo} onChange={(e) => setCourtNo(e.target.value)} />
        </label>
        <label className="field">
          持ち物・ルール(任意)
          <textarea className="textarea" maxLength={1000} rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        {problem && (
          <p className="alert error" role="alert">
            {problem}
          </p>
        )}
        {save.isError && <p className="alert error">保存できませんでした。画面を更新してもう一度お試しください。</p>}
        <div className="row">
          <button className="btn grow" disabled={save.isPending}>
            {save.isPending ? "保存中…" : "保存する"}
          </button>
          <button type="button" className="btn2 grow" onClick={onClose}>
            やめる
          </button>
        </div>
      </form>
    </Sheet>
  );
}
