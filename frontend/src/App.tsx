import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider } from "./auth/AuthProvider";
import { AppShell, TabLayout } from "./components/layout/AppShell";
import { LegacyScreen } from "./components/layout/LegacyScreen";
import { RequireAuth } from "./components/RequireAuth";
import { ChatPage } from "./pages/ChatPage";
import { FriendsPage } from "./pages/FriendsPage";
import { GameCreatePage } from "./pages/GameCreatePage";
import { GameDetailPage } from "./pages/GameDetailPage";
import { GameList } from "./pages/GameList";
import { LoginPage } from "./pages/LoginPage";
import { MessagesPage } from "./pages/MessagesPage";
import { MyGamesPage } from "./pages/MyGamesPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SignupPage } from "./pages/SignupPage";
import { UserPage } from "./pages/UserPage";
import { VenueList } from "./pages/VenueList";

const signedIn = (page: ReactNode) => <RequireAuth>{page}</RequireAuth>;

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<AppShell />}>
            {/* The four tabs */}
            <Route element={<TabLayout />}>
              <Route index element={<GameList />} />
              <Route path="my-games" element={signedIn(<MyGamesPage />)} />
              <Route
                path="messages"
                element={signedIn(
                  <LegacyScreen title="メッセージ" back={false}>
                    <MessagesPage />
                  </LegacyScreen>,
                )}
              />
              <Route
                path="profile"
                element={signedIn(
                  <LegacyScreen title="プロフィール" back={false}>
                    <ProfilePage />
                  </LegacyScreen>,
                )}
              />
            </Route>

            <Route path="login" element={<LoginPage />} />
            <Route path="signup" element={<SignupPage />} />
            <Route path="games/:id" element={<GameDetailPage />} />
            <Route
              path="games/new"
              element={signedIn(
                <LegacyScreen title="試合作成">
                  <GameCreatePage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="games/:gameId/chat"
              element={signedIn(
                <LegacyScreen title="試合チャット">
                  <ChatPage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="messages/:conversationId"
              element={signedIn(
                <LegacyScreen title="メッセージ">
                  <ChatPage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="notifications"
              element={signedIn(
                <LegacyScreen title="お知らせ">
                  <NotificationsPage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="friends"
              element={signedIn(
                <LegacyScreen title="友達">
                  <FriendsPage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="users/:id"
              element={signedIn(
                <LegacyScreen title="プロフィール">
                  <UserPage />
                </LegacyScreen>,
              )}
            />
            <Route
              path="venues"
              element={
                <LegacyScreen title="施設一覧">
                  <VenueList />
                </LegacyScreen>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
