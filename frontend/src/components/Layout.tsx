import { Link, Outlet } from "react-router";
import { useAuth } from "../hooks/useAuth";

export function Layout() {
  const { user, logout } = useAuth();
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
      <Outlet />
    </main>
  );
}
