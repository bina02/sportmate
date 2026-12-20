import { useLocalSearchParams } from "expo-router";
import { ChatView } from "../../../components/chat/ChatView";
import { signedIn } from "../../../components/RequireAuth";

export default signedIn(function GameChatScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return <ChatView gameId={Number(id)} />;
});
