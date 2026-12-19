import { router } from "expo-router";
import { View } from "react-native";
import { AppSettings } from "../components/AppSettings";
import { DeleteAccount } from "../components/DeleteAccount";
import { signedIn } from "../components/RequireAuth";
import { useAuth } from "../hooks/useAuth";
import { go } from "../lib/nav";
import { LinkRow, Stack, TextBtn } from "../ui/kit";
import { Screen } from "../ui/Screen";
import { C } from "../ui/theme";

/** 設定: notifications, the friends list, signing out and leaving. */
export default signedIn(function SettingsScreen() {
  const { logout } = useAuth();
  return (
    <Screen title="設定" back="/profile">
      <View>
        <LinkRow label="プロフィール編集" onPress={() => go("/profile/edit")} />
        <LinkRow label="友達リスト・リクエスト" onPress={() => go("/friends")} />
      </View>
      <AppSettings />
      <Stack style={{ marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: C.lineSoft, alignItems: "flex-start" }}>
        <TextBtn
          danger
          title="ログアウト"
          onPress={() => {
            logout();
            router.replace("/login");
          }}
        />
        <DeleteAccount />
      </Stack>
    </Screen>
  );
});
