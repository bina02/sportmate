import { Redirect } from "expo-router";
import { StyleSheet, View } from "react-native";
import { CoachNote } from "../../components/practice/PracticeSpot";
import { ownGame, PracticeGameView } from "../../components/practice/PracticeGameView";
import { signedIn } from "../../components/RequireAuth";
import { useAuth } from "../../hooks/useAuth";
import { go } from "../../lib/nav";
import { practiceGame } from "../../lib/tutorial";
import { Icon } from "../../ui/Icon";
import { Button, Card, Row, T } from "../../ui/kit";
import { Screen } from "../../ui/Screen";
import { C } from "../../ui/theme";

/** After step 1: the player's own practice game, laid out like a posted game. */
export default signedIn(function PracticeMineScreen() {
  const { user } = useAuth();
  const saved = practiceGame();
  if (!saved) return <Redirect href="/practice/create" />;
  const game = ownGame(saved, user?.nickname ?? "あなた");

  return (
    <Screen title="試合詳細" back="/" footer={<Button title="次は参加してみる" onPress={() => go("/practice/join")} />}>
      <PracticeGameView
        seated
        game={game}
        top={
          <>
            <Card>
              <Row style={{ alignItems: "flex-start", gap: 12 }}>
                <View style={s.icon}>
                  <Icon name="check" size={18} color={C.success} />
                </View>
                <View style={{ flex: 1 }}>
                  <T strong>試合を作りました(練習)</T>
                  <T muted small style={{ marginTop: 2 }}>
                    本番ではここからLINEやXで共有して、参加者を集めます。
                  </T>
                </View>
              </Row>
            </Card>
            <CoachNote>
              ステップ1クリア!あなたはこの試合のホストです。次は参加する側を体験しましょう。コーチの試合に参加してみてください。
            </CoachNote>
          </>
        }
      />
    </Screen>
  );
});

const s = StyleSheet.create({
  icon: { width: 36, height: 36, borderRadius: 11, backgroundColor: C.successSoft, alignItems: "center", justifyContent: "center" },
});
