import { MyGamesSection } from "../../components/MyGamesSection";
import { signedIn } from "../../components/RequireAuth";
import { Screen } from "../../ui/Screen";

export default signedIn(function MyGamesScreen() {
  return (
    <Screen title="マイ試合" back="/profile" bottomInset={false}>
      <MyGamesSection />
    </Screen>
  );
});
