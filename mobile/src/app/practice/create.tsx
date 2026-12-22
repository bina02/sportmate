import { GameCreateForm } from "../../components/game/GameCreateForm";
import { signedIn } from "../../components/RequireAuth";

/**
 * Step 1 of the practice: post a game on the very screens of 試合を作る, with the coach
 * explaining each step. Nothing is sent; the game is kept on this device to show it back.
 */
export default signedIn(function PracticeCreateScreen() {
  return <GameCreateForm practice />;
});
