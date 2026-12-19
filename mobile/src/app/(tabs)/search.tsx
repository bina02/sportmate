import { RefreshControl } from "react-native";
import { GameCard } from "../../components/GameCard";
import { SportFilter } from "../../components/game/SportPicker";
import { useAuth } from "../../hooks/useAuth";
import { useGameSearch } from "../../hooks/useGameSearch";
import { useUnreadNotificationCount } from "../../hooks/useNotifications";
import { useReferenceData } from "../../hooks/useReferenceData";
import { go } from "../../lib/nav";
import type { Period } from "../../lib/time";
import { Alert, Btn2, Chip, Chips, Empty, IconButton, Loading, Select, T } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { C } from "../../ui/theme";

const PERIODS: { value: Period; label: string }[] = [
  { value: "", label: "すべての日程" },
  { value: "3h", label: "3時間以内" },
  { value: "today", label: "今日" },
  { value: "tomorrow", label: "明日" },
  { value: "weekend", label: "今週末" },
  { value: "week", label: "7日以内" },
];

const RADII = [0, 1, 3, 5, 10, 20].map((km) => ({ value: km, label: km === 0 ? "距離指定なし" : `${km}km以内` }));

/** さがす: find a game by sport, area and day. */
export default function SearchTab() {
  const { sports, areas } = useReferenceData();
  const { filters, update, games, locating, sortByDistance } = useGameSearch();
  const near = filters.sort === "near";
  const { user } = useAuth();
  const unread = useUnreadNotificationCount();

  const actions = user ? (
    <IconButton name="bell" label={unread > 0 ? `お知らせ(未読${unread}件)` : "お知らせ"} badge={unread} onPress={() => go("/notifications")} />
  ) : (
    <Btn2 small title="ログイン" onPress={() => go("/login")} />
  );

  return (
    <Screen
      title="さがす"
      actions={actions}
      bottomInset={false}
      refreshControl={<RefreshControl refreshing={games.isRefetching} onRefresh={() => void games.refetch()} tintColor={C.muted} />}
    >
      <SportFilter sports={sports} value={filters.sport} onSelect={(code) => update({ sport: code })} />

      <Chips>
        <Chip
          icon="pin"
          label={locating.state === "locating" ? "現在地を確認中…" : "近い順"}
          on={near}
          onPress={() => locating.state !== "locating" && sortByDistance(!near)}
        />
        {near && <Select compact title="距離" value={filters.radiusKm} options={RADII} onChange={(radiusKm) => update({ radiusKm })} />}
        <Select
          compact
          title="エリア"
          value={filters.area}
          options={[{ value: "", label: "すべてのエリア" }, ...areas.map((a) => ({ value: a, label: a }))]}
          onChange={(area) => update({ area })}
        />
        <Select compact title="日程" value={filters.period} options={PERIODS} onChange={(period) => update({ period })} />
        <Chip label="空きあり" on={filters.hasSeats} onPress={() => update({ hasSeats: !filters.hasSeats })} />
        {user && <Chip label="フレンドの試合" on={filters.friends} onPress={() => update({ friends: !filters.friends })} />}
      </Chips>

      {locating.state === "denied" && (
        <Alert tone="info">位置情報の利用が許可されていません。近い順で探すには、端末の設定でSportMateの位置情報を「許可」にしてから、もう一度「近い順」を押してください。</Alert>
      )}
      {locating.state === "unavailable" && <Alert tone="info">現在地を取得できませんでした。電波の良い場所でもう一度お試しいただくか、エリアで絞り込んでください。</Alert>}

      {games.isPending && <Loading />}
      {games.isError && <Alert>試合を読み込めませんでした。</Alert>}
      {games.data?.length === 0 && (
        <Empty>
          <T muted style={{ fontSize: 14, textAlign: "center" }}>
            {near && filters.radiusKm > 0 ? `${filters.radiusKm}km以内に試合はまだありません。` : "条件に合う試合はまだありません。"}
          </T>
          <T muted center>
            条件を変えるか、自分で試合を作って仲間を募集しましょう。
          </T>
        </Empty>
      )}
      {games.data?.map((g) => <GameCard key={g.id} game={g} />)}
    </Screen>
  );
}
