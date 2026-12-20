import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { searchGames } from "../../api/games";
import { FeaturedGameCard } from "../../components/GameCard";
import { HomeTodos, MonthRecord, NextGameCard, SectionHead } from "../../components/home";
import { PracticeSpot } from "../../components/practice/PracticeSpot";
import { RequireAuth } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { useUnreadNotificationCount } from "../../hooks/useNotifications";
import { go } from "../../lib/nav";
import { practicePending } from "../../lib/tutorial";
import { Icon } from "../../ui/Icon";
import { Alert, Avatar, Button, Loading, T, TextBtn } from "../../ui/kit";
import { C, PAD } from "../../ui/theme";

const FEATURED = 5;

/**
 * Home is about you: your next game, what you have to do, your month in numbers,
 * then a few games picked for you. Browsing every game is さがす's job.
 * The first screen for signed-out visitors is the login screen.
 */
export default function HomeTab() {
  return (
    <RequireAuth>
      <Home />
    </RequireAuth>
  );
}

function Home() {
  const { user } = useAuth();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const unread = useUnreadNotificationCount();
  const sports = (user?.sports.map((s) => s.sport) ?? []).sort().join(",");
  // A new player starts with the practice game, until they play or skip it.
  const [skipped, setSkipped] = useState(false);
  const practice = !!user && !skipped && practicePending();

  // Your sports first; if none of them has a game, the soonest open games. Games you
  // host or have already applied to are left out: those are under 次の試合 and マイ試合.
  const picked = useQuery({
    queryKey: ["games", "home", sports, user?.id ?? null],
    queryFn: () => searchGames({ sports, has_seats: true, exclude_mine: !!user, limit: FEATURED }),
    enabled: sports !== "",
  });
  const usePicked = sports !== "" && !(picked.isSuccess && picked.data.length === 0);
  const soonest = useQuery({
    queryKey: ["games", "home", "", user?.id ?? null],
    queryFn: () => searchGames({ has_seats: true, exclude_mine: !!user, limit: FEATURED }),
    enabled: !usePicked,
  });
  const games = usePicked ? picked : soonest;
  const featured = games.data ?? [];
  const cardWidth = Math.min(330, width * 0.78);
  const dim = practice ? { opacity: 0.35 } : null;

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      <View style={[s.header, { paddingTop: insets.top + 10 }]}>
        {user && (
          <Pressable onPress={() => go("/profile")} accessibilityLabel="マイページ">
            <Avatar person={user} size="home" ring />
          </Pressable>
        )}
        <View style={{ flex: 1, minWidth: 0 }}>
          {user && (
            <Text style={s.name} numberOfLines={1}>
              {user.nickname}
            </Text>
          )}
        </View>
        <Pressable style={s.round} onPress={() => go("/notifications")} accessibilityLabel={unread > 0 ? `お知らせ(未読${unread}件)` : "お知らせ"}>
          <Icon name="bell" size={19} color={C.text2} />
          {unread > 0 && <View style={s.dot} />}
        </Pressable>
      </View>

      <ScrollView contentContainerStyle={s.body}>
        {practice && <PracticeSpot onSkip={() => setSkipped(true)} />}
        <View style={[{ gap: 22 }, dim]} pointerEvents={practice ? "none" : "auto"}>
          <NextGameCard />
          <HomeTodos />
          <MonthRecord />
          {games.isPending && games.fetchStatus !== "idle" && <Loading />}
          {games.isError && <Alert>試合を読み込めませんでした。</Alert>}

          {featured.length > 0 && (
            <View style={{ gap: 8 }}>
              <SectionHead title="あなたにおすすめ" link="すべて見る" onLink={() => go("/search")} />
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                snapToInterval={cardWidth + 12}
                decelerationRate="fast"
                style={{ marginHorizontal: -PAD }}
                contentContainerStyle={{ paddingHorizontal: PAD, gap: 12, paddingBottom: 4 }}
              >
                {featured.map((g) => (
                  <FeaturedGameCard key={g.id} game={g} width={cardWidth} />
                ))}
              </ScrollView>
            </View>
          )}

          {games.isSuccess && featured.length === 0 && (
            <View style={s.emptyCard}>
              <View style={s.emptyIcon}>
                <Icon name="calendar" size={36} color={C.primaryStrong} />
              </View>
              <T strong>近くの試合がまだありません</T>
              <T muted>最初の試合を作って、仲間を集めよう。</T>
              <Button icon="plus" title="試合を作る" onPress={() => go("/games/new")} />
              <TextBtn muted title="条件を変えて探す ›" onPress={() => go("/search")} />
            </View>
          )}
        </View>
      </ScrollView>
    </View>
  );
}

const s = StyleSheet.create({
  header: { flexDirection: "row", alignItems: "center", gap: 10, paddingHorizontal: PAD, paddingBottom: 10, backgroundColor: C.bg },
  name: { fontSize: 17, fontWeight: "900", color: C.text },
  round: { width: 42, height: 42, borderRadius: 14, backgroundColor: C.surfaceSoft, alignItems: "center", justifyContent: "center" },
  dot: { position: "absolute", top: 9, right: 10, width: 8, height: 8, borderRadius: 4, backgroundColor: C.badge, borderWidth: 2, borderColor: C.surfaceSoft },
  body: { gap: 22, paddingTop: 8, paddingHorizontal: PAD, paddingBottom: 24 },
  emptyCard: { borderWidth: 1.5, borderStyle: "dashed", borderColor: C.line, borderRadius: 24, paddingVertical: 28, paddingHorizontal: 22, alignItems: "center", gap: 10 },
  emptyIcon: { width: 80, height: 80, borderRadius: 40, backgroundColor: C.surfaceSoft, alignItems: "center", justifyContent: "center" },
});
