import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider } from "./auth/AuthProvider";
import { PhoneVerificationProvider } from "./phone/PhoneVerification";
import { AppShell, TabLayout } from "./components/layout/AppShell";
import { AppStartGate, RequireAuth } from "./components/RequireAuth";
import { ChatPage } from "./pages/ChatPage";
import { CheckInPage } from "./pages/CheckInPage";
import { FriendsPage } from "./pages/FriendsPage";
import { GameCreatePage } from "./pages/GameCreatePage";
import { GameDetailPage } from "./pages/GameDetailPage";
import { GameList } from "./pages/GameList";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { MessagesPage } from "./pages/MessagesPage";
import { MyGamesPage } from "./pages/MyGamesPage";
import { OAuthCallbackPage } from "./pages/OAuthCallbackPage";
import { PracticePage } from "./pages/PracticePage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ProfileEditPage } from "./pages/ProfileEditPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SeatOfferPage } from "./pages/SeatOfferPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SocialSignupPage } from "./pages/SocialSignupPage";
import { UserPage } from "./pages/UserPage";
import { WelcomeProfilePage } from "./pages/welcome/WelcomeProfilePage";
import { WelcomeSportsPage } from "./pages/welcome/WelcomeSportsPage";

const signedIn = (page: ReactNode) => <RequireAuth>{page}</RequireAuth>;

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <PhoneVerificationProvider>
        <Routes>
          <Route element={<AppShell />}>
            {/* The tabs; 試合を作る in the middle opens its own screen */}
            <Route element={<TabLayout />}>
              <Route index element={<AppStartGate><HomePage /></AppStartGate>} />
              <Route path="search" element={<GameList />} />
              <Route path="my-games" element={signedIn(<MyGamesPage />)} />
              <Route path="messages" element={signedIn(<MessagesPage />)} />
              <Route path="profile" element={signedIn(<ProfilePage />)} />
            </Route>

            <Route path="login" element={<LoginPage />} />
            {/* Email sign-up was removed; old links land on the login page. */}
            <Route path="signup" element={<Navigate to="/login" replace />} />
            <Route path="signup/social" element={<SocialSignupPage />} />
            <Route path="auth/callback/:provider" element={<OAuthCallbackPage />} />
            <Route path="welcome/sports" element={signedIn(<WelcomeSportsPage />)} />
            <Route path="welcome/profile" element={signedIn(<WelcomeProfilePage />)} />
            <Route path="practice" element={signedIn(<PracticePage />)} />
            <Route path="games/:id" element={<GameDetailPage />} />
            <Route path="games/new" element={signedIn(<GameCreatePage />)} />
            <Route path="games/:id/check-in" element={signedIn(<CheckInPage />)} />
            <Route path="profile/edit" element={signedIn(<ProfileEditPage />)} />
            <Route path="settings" element={signedIn(<SettingsPage />)} />
            <Route path="games/:id/offer" element={signedIn(<SeatOfferPage />)} />
            <Route path="games/:gameId/chat" element={signedIn(<ChatPage />)} />
            <Route path="messages/:conversationId" element={signedIn(<ChatPage />)} />
            <Route path="notifications" element={signedIn(<NotificationsPage />)} />
            <Route path="friends" element={signedIn(<FriendsPage />)} />
            <Route path="users/:id" element={signedIn(<UserPage />)} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
        </PhoneVerificationProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
