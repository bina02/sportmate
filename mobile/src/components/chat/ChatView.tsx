import * as Clipboard from "expo-clipboard";
import { Link, router } from "expo-router";
import { useRef, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View, type ScrollViewInstance } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { isAccountRestricted } from "../../api/errors";
import { useAuth } from "../../hooks/useAuth";
import { useChat } from "../../hooks/useChat";
import { useGameDetail } from "../../hooks/useGameDetail";
import { useGuestCounts } from "../../hooks/useGuestCounts";
import { AGE_GROUP_LABELS } from "../../lib/labels";
import { formatTime } from "../../lib/time";
import type { Message } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { Alert, Avatar, Empty, Loading, T, TextBtn } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { Sheet } from "../../ui/Sheet";
import { useToast } from "../../ui/Toast";
import { SportCover } from "../../ui/SportCover";
import { C, PAD } from "../../ui/theme";
import { isMinorStudent } from "../AttendanceCard";
import { GameTabs } from "../game/GameTabs";
import { MenuDivider, MenuRow, REPORTED, ReportSheet } from "../report/ReportSheet";
import { LeaveChatSheet } from "./LeaveChat";

/** A DM (`/messages/[conversationId]`) or a game's chat (`/games/[id]/chat`). */
export function ChatView({ conversationId, gameId }: { conversationId?: number; gameId?: number }) {
  const { user } = useAuth();
  const chat = useChat({ conversationId, gameId });
  const { data: game } = useGameDetail(gameId ?? NaN);
  // Who brought guests, so a name reads 「田中 +3」.
  const guests = useGuestCounts(gameId);
  const [draft, setDraft] = useState("");
  const [leaving, setLeaving] = useState(false);
  // A message held down: copy it, or report it.
  const [held, setHeld] = useState<Message | null>(null);
  const [reporting, setReporting] = useState<Message | null>(null);
  const { toast, show: showToast } = useToast();
  const scroller = useRef<ScrollViewInstance>(null);
  const insets = useSafeAreaInsets();
  const count = chat.messages.length;

  const c = chat.conversation;
  const other = c?.other;
  const tabs = gameId !== undefined ? <GameTabs gameId={gameId} active="chat" /> : undefined;

  if (chat.notAllowed) {
    return (
      <Screen title={gameId !== undefined ? "試合チャット" : "メッセージ"} back below={tabs}>
        <Empty>
          {chat.left
            ? "このチャットからは退出済みです。"
            : gameId !== undefined
              ? "試合チャットは参加が確定した人だけが見られます。"
              : "このメッセージは表示できません。"}
        </Empty>
      </Screen>
    );
  }

  const submit = () => {
    const body = draft.trim();
    if (!body) return;
    chat.send(body, { onSuccess: () => setDraft("") });
  };

  const composer =
    c && !c.can_send ? (
      <T muted center>
        {c.type === "GAME" ? "試合が終わったため、閲覧のみできます。" : "友達ではないため、メッセージを送れません。"}
      </T>
    ) : (
      <View style={s.composer}>
        {/* Return starts a new line; only the button sends. */}
        <TextInput
          style={s.composerInput}
          accessibilityLabel="メッセージ"
          placeholder="メッセージを入力"
          placeholderTextColor={C.faint}
          multiline
          maxLength={2000}
          value={draft}
          onChangeText={setDraft}
        />
        <Pressable
          style={[s.sendBtn, (chat.sending || !draft.trim()) && { backgroundColor: C.primaryDisabled }]}
          accessibilityRole="button"
          accessibilityLabel="送信"
          disabled={chat.sending || !draft.trim()}
          onPress={submit}
        >
          <Icon name="send" size={20} color={chat.sending || !draft.trim() ? C.muted : C.onPrimary} />
        </Pressable>
      </View>
    );

  const title = other ? (
    <Link href={`/users/${other.id}`} asChild>
      <Pressable style={s.titleRow}>
        <Avatar person={other} size="sm" />
        <Text style={s.titleText} numberOfLines={1}>
          {other.nickname}
        </Text>
      </Pressable>
    </Link>
  ) : game ? (
    <View style={s.titleRow}>
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" style={s.titleThumb} />
      <Text style={s.titleText} numberOfLines={1}>
        {c?.title ?? game.title}
      </Text>
    </View>
  ) : (
    (c?.title ?? "チャット")
  );

  return (
    <Screen
      title={title}
      back
      actions={c?.can_leave && <TextBtn danger small title="退出する" onPress={() => setLeaving(true)} />}
      below={tabs}
      scroll={false}
    >
      <ScrollView
        ref={scroller}
        style={{ flex: 1 }}
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="interactive"
        // Loading older messages adds them above: keep what is on screen where it was.
        maintainVisibleContentPosition={{ minIndexForVisible: 0 }}
        // Follow the conversation when a new message comes in at the bottom.
        onContentSizeChange={() => !chat.loadingOlder && scroller.current?.scrollToEnd({ animated: false })}
      >
        {other && isMinorStudent(other.age_group) && (
          <Alert tone="info">
            {other.nickname}さんは{AGE_GROUP_LABELS[other.age_group]}
            です。メッセージは友達同士でのみ送れます。困ったことがあれば、プロフィールからブロックできます。
          </Alert>
        )}
        {c?.type === "GAME" && (
          <T muted small center>
            参加が確定した人だけが見られるチャットです。
          </T>
        )}
        {chat.loading && <Loading />}
        {!chat.loading && count === 0 && <Empty>最初のメッセージを送ってみましょう。</Empty>}

        {chat.hasOlder && (
          <TextBtn
            muted
            small
            style={{ alignSelf: "center" }}
            title={chat.loadingOlder ? "読み込み中…" : "以前のメッセージを表示"}
            disabled={chat.loadingOlder}
            onPress={chat.loadOlder}
          />
        )}
        <View style={{ gap: 8 }}>
          {chat.messages.map((m, i) => (
            <Bubble
              key={m.id}
              message={m}
              mine={m.sender.id === user?.id}
              guests={guests.get(m.sender.id) ?? 0}
              showName={c?.type === "GAME" && chat.messages[i - 1]?.sender.id !== m.sender.id}
              showAvatar={c?.type === "GAME" && chat.messages[i + 1]?.sender.id !== m.sender.id}
              onHold={() => setHeld(m)}
            />
          ))}
        </View>
        {chat.sendFailed && (
          <Alert>{isAccountRestricted(chat.sendError) ? "アカウントが制限されているため、送信できません。" : "送信できませんでした。"}</Alert>
        )}
      </ScrollView>
      <View style={[s.composerBar, { paddingBottom: 10 + insets.bottom }]}>{composer}</View>
      {held && (
        <Sheet title="メッセージ" onClose={() => setHeld(null)}>
          <MenuRow
            icon="copy"
            label="コピー"
            onPress={() => {
              Clipboard.setStringAsync(held.body);
              setHeld(null);
            }}
          />
          {held.sender.id !== user?.id && (
            <>
              <MenuDivider />
              <MenuRow
                icon="flag"
                label="通報する"
                danger
                onPress={() => {
                  setReporting(held);
                  setHeld(null);
                }}
              />
            </>
          )}
        </Sheet>
      )}
      {reporting && (
        <ReportSheet
          target={reporting.sender}
          messageId={reporting.id}
          onClose={() => setReporting(null)}
          onReported={() => {
            setReporting(null);
            showToast(REPORTED);
          }}
        />
      )}
      {toast}
      {leaving && c && <LeaveChatSheet conversation={c} onClose={() => setLeaving(false)} onLeft={() => router.replace("/messages")} />}
    </Screen>
  );
}

function Bubble({
  message,
  mine,
  guests,
  showName,
  showAvatar,
  onHold,
}: {
  message: Message;
  mine: boolean;
  guests: number;
  showName: boolean;
  showAvatar: boolean;
  onHold: () => void;
}) {
  // Messages from someone the viewer blocked stay folded until tapped.
  const [unfolded, setUnfolded] = useState(false);
  const profile = `/users/${message.sender.id}` as const;
  return (
    <View style={{ alignItems: mine ? "flex-end" : "flex-start", gap: 2 }}>
      {!mine && showName && (
        <Link href={profile} style={s.sender}>
          {message.sender.nickname}
          {guests > 0 && ` +${guests}`}
        </Link>
      )}
      <View style={[s.bubbleRow, mine && { flexDirection: "row-reverse" }]}>
        {!mine &&
          (showAvatar ? (
            // Tapping someone's picture opens their profile.
            <Link href={profile} asChild>
              <Pressable accessibilityLabel={`${message.sender.nickname}さんのプロフィール`}>
                <Avatar person={message.sender} size="sm" />
              </Pressable>
            </Link>
          ) : (
            <View style={{ width: 28 }} />
          ))}
        {message.sender_blocked && !unfolded ? (
          <Pressable style={[s.bubble, mine && s.mine]} onPress={() => setUnfolded(true)}>
            <Text style={{ color: C.muted, fontSize: 13 }}>ブロックしたユーザーのメッセージ(タップで表示)</Text>
          </Pressable>
        ) : (
          // Holding a message opens copy and report.
          <Pressable style={[s.bubble, mine && s.mine]} onLongPress={onHold} delayLongPress={400}>
            <Text style={s.bubbleText}>{message.body}</Text>
          </Pressable>
        )}
        <Text style={s.sentAt}>{formatTime(message.created_at)}</Text>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  body: { padding: PAD, gap: 10, flexGrow: 1, justifyContent: "flex-end" },
  titleRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  titleText: { color: C.text, fontSize: 17, fontWeight: "700", flexShrink: 1 },
  titleThumb: { width: 32, height: 32, borderRadius: 8 },
  sender: { fontSize: 12, color: C.muted, paddingLeft: 38 },
  bubbleRow: { flexDirection: "row", alignItems: "flex-end", gap: 6, maxWidth: "85%" },
  bubble: {
    paddingVertical: 8,
    paddingHorizontal: 12,
    borderRadius: 18,
    borderBottomLeftRadius: 6,
    backgroundColor: C.elevated,
    flexShrink: 1,
  },
  mine: { backgroundColor: C.primary, borderBottomLeftRadius: 18, borderBottomRightRadius: 6 },
  bubbleText: { color: C.text, fontSize: 15, lineHeight: 22 },
  sentAt: { fontSize: 11, color: C.faint },
  composerBar: { paddingHorizontal: PAD, paddingTop: 10, borderTopWidth: 1, borderTopColor: C.lineSoft, backgroundColor: C.bg },
  composer: { flexDirection: "row", gap: 8, alignItems: "flex-end" },
  composerInput: {
    flex: 1,
    minHeight: 44,
    maxHeight: 120,
    paddingHorizontal: 16,
    paddingTop: 11,
    paddingBottom: 11,
    borderRadius: 22,
    backgroundColor: C.surfaceSoft,
    color: C.text,
    fontSize: 15,
    lineHeight: 20,
  },
  sendBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: C.primary, alignItems: "center", justifyContent: "center" },
});
