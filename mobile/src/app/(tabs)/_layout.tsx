import { router } from "expo-router";
import { Tabs, type BottomTabBarProps } from "expo-router/js-tabs";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useUnreadCount } from "../../hooks/useChat";
import { Icon, type IconName } from "../../ui/Icon";
import { CountBadge } from "../../ui/kit";
import { C } from "../../ui/theme";

const TABS: { name: string; label: string; icon: IconName }[] = [
  { name: "index", label: "ホーム", icon: "home" },
  { name: "search", label: "さがす", icon: "search" },
  { name: "create", label: "試合を作る", icon: "plus" },
  { name: "messages", label: "チャット", icon: "chat" },
  { name: "profile", label: "マイページ", icon: "user" },
];

/** The tab bar; 試合を作る in the middle opens its own screen over the tabs. */
function BottomNav({ state, navigateToTab }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  const unread = useUnreadCount();
  const current = state.routes[state.index]?.name;
  return (
    <View style={[s.nav, { height: 64 + insets.bottom, paddingBottom: insets.bottom }]} accessibilityRole="tabbar">
      {TABS.map((tab) => {
        if (tab.name === "create")
          return (
            <Pressable key={tab.name} style={s.tab} onPress={() => router.push("/games/new")} accessibilityLabel={tab.label} accessibilityRole="button">
              <View style={s.createBtn}>
                <Icon name="plus" size={24} color="#fff" />
              </View>
            </Pressable>
          );
        const on = current === tab.name;
        return (
          <Pressable
            key={tab.name}
            style={s.tab}
            onPress={() => {
              const route = state.routes.find((r) => r.name === tab.name);
              if (route) navigateToTab(route.key);
            }}
            accessibilityRole="tab"
            accessibilityState={{ selected: on }}
            accessibilityLabel={tab.label}
          >
            <Icon name={tab.icon} color={on ? C.text : C.muted} />
            <Text style={[s.label, on && { color: C.text, fontWeight: "700" }]}>{tab.label}</Text>
            {tab.name === "messages" && unread > 0 && <CountBadge count={unread} style={{ position: "absolute", top: 4, left: "50%", marginLeft: 4 }} />}
          </Pressable>
        );
      })}
    </View>
  );
}

export default function TabLayout() {
  return (
    <Tabs tabBar={(props) => <BottomNav {...props} />} screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: C.bg } }}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="search" />
      <Tabs.Screen name="messages" />
      <Tabs.Screen name="profile" />
      <Tabs.Screen name="my-games" />
    </Tabs>
  );
}

const s = StyleSheet.create({
  nav: { flexDirection: "row", backgroundColor: "rgba(11,13,17,0.97)", borderTopWidth: 1, borderTopColor: C.lineSoft },
  tab: { flex: 1, alignItems: "center", justifyContent: "center", gap: 2 },
  label: { fontSize: 11, color: C.muted },
  createBtn: {
    width: 50,
    height: 50,
    marginTop: -4,
    borderRadius: 17,
    backgroundColor: C.primary,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: C.primary,
    shadowOpacity: 0.45,
    shadowRadius: 11,
    shadowOffset: { width: 0, height: 8 },
    elevation: 8,
  },
});
