import { useLocalSearchParams } from "expo-router";
import { ChatView } from "../../components/chat/ChatView";
import { signedIn } from "../../components/RequireAuth";

export default signedIn(function DirectMessageScreen() {
  const { conversationId } = useLocalSearchParams<{ conversationId: string }>();
  return <ChatView conversationId={Number(conversationId)} />;
});
