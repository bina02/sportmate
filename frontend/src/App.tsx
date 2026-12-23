import { lazy, type ComponentType, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { AuthProvider } from "./auth/AuthProvider";
// The phone screen shares its module with the provider, which is in the entry chunk anyway.
import { PhoneVerificationProvider, PhoneVerifyPage } from "./phone/PhoneVerification";
import { AppShell, TabLayout } from "./components/layout/AppShell";
import { AppStartGate, RequireAuth } from "./components/RequireAuth";
import { GameDetailPage } from "./pages/GameDetailPage";
import { GameList } from "./pages/GameList";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { MessagesPage } from "./pages/MessagesPage";
import { MyGamesPage } from "./pages/MyGamesPage";
import { ProfilePage } from "./pages/ProfilePage";

/**
 * Screens off the tab bar load on demand, so the first paint only pulls the tab
 * screens (and the login page). Heavy libraries such as the Maps loader
 * (GameCreatePage) and the QR renderer (CheckInPage) stay out of the entry chunk.
 * AppShell wraps the outlet in a Suspense boundary.
 */
function page<K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) {
  return lazy(() => load().then((m) => ({ default: m[name] })));
}

const ChatPage = page(() => import("./pages/ChatPage"), "ChatPage");
const CheckInPage = page(() => import("./pages/CheckInPage"), "CheckInPage");
const FriendsPage = page(() => import("./pages/FriendsPage"), "FriendsPage");
const GameCreatePage = page(() => import("./pages/GameCreatePage"), "GameCreatePage");
const OAuthCallbackPage = page(() => import("./pages/OAuthCallbackPage"), "OAuthCallbackPage");
const PracticePage = page(() => import("./pages/PracticePage"), "PracticePage");
const PracticeCreatePage = page(() => import("./pages/PracticeCreatePage"), "PracticeCreatePage");
const PracticeMinePage = page(() => import("./pages/PracticeGamePages"), "PracticeMinePage");
const PracticePickPage = page(() => import("./pages/PracticeGamePages"), "PracticePickPage");
const PracticeJoinPage = page(() => import("./pages/PracticeGamePages"), "PracticeJoinPage");
const NotificationsPage = page(() => import("./pages/NotificationsPage"), "NotificationsPage");
const ProfileEditPage = page(() => import("./pages/ProfileEditPage"), "ProfileEditPage");
const SeatOfferPage = page(() => import("./pages/SeatOfferPage"), "SeatOfferPage");
const SettingsPage = page(() => import("./pages/SettingsPage"), "SettingsPage");
const SocialSignupPage = page(() => import("./pages/SocialSignupPage"), "SocialSignupPage");
const UserPage = page(() => import("./pages/UserPage"), "UserPage");
const AdminReportsPage = page(() => import("./pages/AdminReportsPage"), "AdminReportsPage");
const WelcomeProfilePage = page(() => import("./pages/welcome/WelcomeProfilePage"), "WelcomeProfilePage");
const WelcomeSportsPage = page(() => import("./pages/welcome/WelcomeSportsPage"), "WelcomeSportsPage");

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
            <Route path="verify-phone" element={signedIn(<PhoneVerifyPage />)} />
            {/* The practice: post a game, see it, pick one of the coach's games and join it, then its chat */}
            <Route path="practice/create" element={signedIn(<PracticeCreatePage />)} />
            <Route path="practice/mine" element={signedIn(<PracticeMinePage />)} />
            <Route path="practice/pick" element={signedIn(<PracticePickPage />)} />
            <Route path="practice/join/:pick" element={signedIn(<PracticeJoinPage />)} />
            {/* Links from before the pick step: the list comes first now. */}
            <Route path="practice/join" element={<Navigate to="/practice/pick" replace />} />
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
            <Route path="admin/reports" element={signedIn(<AdminReportsPage />)} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
        </PhoneVerificationProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
