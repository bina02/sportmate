import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { View } from "react-native";
import { editGame, type GameEdit } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { TAGLINE_MAX } from "../../hooks/useGameForm";
import { myGamesKey } from "../../hooks/useMyGames";
import type { GameDetail } from "../../types/api";
import { Alert, Btn2, Button, Field, Input, Row, T } from "../../ui/kit";
import { Sheet } from "../../ui/Sheet";

/**
 * The host edits a posted game. Only what cannot hurt the players already in it: the
 * words, more seats and a lower minimum. The rest stays as posted (docs/games.md).
 */
export function EditGame({ game }: { game: GameDetail }) {
  const [editing, setEditing] = useState(false);
  return (
    <>
      <Btn2 small title="試合内容を編集" style={{ alignSelf: "flex-start" }} onPress={() => setEditing(true)} />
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

  const submit = () => {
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
      <T muted small>
        参加者が困らない変更だけできます。定員は増やすだけ、最少人数は減らすだけです。日時や場所を変えるときは、中止して新しく作り直してください。
      </T>
      <Field label="タイトル">
        <Input maxLength={60} value={title} onChangeText={setTitle} />
      </Field>
      <Field
        label="ひとこと"
        right={
          <T muted small>
            任意・{tagline.length} / {TAGLINE_MAX}
          </T>
        }
      >
        <Input maxLength={TAGLINE_MAX} value={tagline} onChangeText={setTagline} />
      </Field>
      <Row gap={12}>
        <View style={{ flex: 1 }}>
          <Field label="定員(増やすだけ)">
            <Input keyboardType="number-pad" value={capacity} onChangeText={setCapacity} />
          </Field>
        </View>
        {game.min_players ? (
          <View style={{ flex: 1 }}>
            <Field label="最少人数(減らすだけ)">
              <Input keyboardType="number-pad" value={minPlayers} onChangeText={setMinPlayers} />
            </Field>
          </View>
        ) : null}
      </Row>
      {Number(capacity) > game.capacity && (
        <T muted small>
          増えた席は、キャンセル待ちの人から順に入ります。
        </T>
      )}
      <Field label="コート番号(任意)">
        <Input maxLength={20} value={courtNo} onChangeText={setCourtNo} />
      </Field>
      <Field label="持ち物・ルール(任意)">
        <Input multiline maxLength={1000} value={notes} onChangeText={setNotes} />
      </Field>
      {problem && <Alert>{problem}</Alert>}
      {save.isError && <Alert>保存できませんでした。画面を更新してもう一度お試しください。</Alert>}
      <Row>
        <Button title={save.isPending ? "保存中…" : "保存する"} disabled={save.isPending} onPress={submit} style={{ flex: 1, alignSelf: "auto" }} />
        <Btn2 grow title="やめる" onPress={onClose} style={{ height: 54 }} />
      </Row>
    </Sheet>
  );
}
