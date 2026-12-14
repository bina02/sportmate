import { Link, NavLink, Outlet } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { useUnreadCount } from "../hooks/useChat";
import { useLiveEvents } from "../hooks/useLiveEvents";

export function Layout() {
  const { user, logout } = useAuth();
  useLiveEvents();
  const unread = useUnreadCount();
  return (
    <main className="page">
      <header className="header">
        <Link to="/" className="brand">
          スポーツメイト
        </Link>
        <nav className="account">
          {user ? (
            <>
              <Link to="/profile">{user.nickname}</Link>
              <button className="link" onClick={logout}>
                ログアウト
              </button>
            </>
          ) : (
            <>
              <Link to="/login">ログイン</Link>
              <Link to="/signup" className="pill">
                新規登録
              </Link>
            </>
          )}
        </nav>
      </header>
      <nav className="tabs">
        <NavLink to="/" end>
          試合
        </NavLink>
        <NavLink to="/venues">施設</NavLink>
        {user && <NavLink to="/friends">フレンド</NavLink>}
        {user && (
          <NavLink to="/messages">
            メッセージ{unread > 0 && <span className="unread">{unread}</span>}
          </NavLink>
        )}
        <NavLink to="/games/new" className="create">
          ＋ 試合を作る
        </NavLink>
      </nav>
      <Outlet />
    </main>
  );
}
