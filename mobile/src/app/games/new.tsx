import { GameCreateForm } from "../../components/game/GameCreateForm";
import { signedIn } from "../../components/RequireAuth";

/** Post a game. */
export default signedIn(function GameCreateScreen() {
  return <GameCreateForm />;
});
