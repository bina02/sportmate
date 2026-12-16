import { useState } from "react";
import { Link } from "react-router";
import { FeaturedGameCard } from "../components/GameCard";
import { HomeTodos } from "../components/HomeTodos";
import { MonthRecord } from "../components/MonthRecord";
import { NextGameCard } from "../components/NextGameCard";
import { PracticeSpot } from "../components/practice/PracticeSpot";
import { Loading } from "../components/layout/Screen";
import { AppLogo } from "../components/ui/AppLogo";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useGameSearch } from "../hooks/useGameSearch";
import { useUnreadNotificationCount } from "../hooks/useNotifications";
import { practicePending } from "../tutorial";

/**
 * Home is about you: your next game, what you have to do, your month in numbers,
 * then a few games picked for you. Browsing every game is さがす's job.
 */
export function HomePage() {
  const { user } = useAuth();
  const unread = useUnreadNotificationCount();
  const { games } = useGameSearch();
  const mine = new Set(user?.sports.map((s) => s.sport) ?? []);
  // A new player starts with the practice game, until they play or skip it.
  const [skipped, setSkipped] = useState(false);
  const practice = !!user && !skipped && practicePending();

  const all = games.data ?? [];
  const open = all.filter((g) => g.remaining > 0 && g.status !== "CANCELLED" && g.status !== "FINISHED");
  // Your sports first; if none of them has a game, the soonest open games.
  const picked = open.filter((g) => mine.has(g.sport.code));
  const featured = (picked.length > 0 ? picked : open).slice(0, 5);

  return (
    <div className="screen">
      <header className="home-header">
        {user ? (
          <Link to="/profile" className="plain-link" aria-label="マイページ">
            <Avatar person={user} />
          </Link>
        ) : (
          <span className="brand small-brand row">
            <AppLogo size={30} />
            SportMate
          </span>
        )}
        <div className="grow home-name">
          {user && <span className="ellipsis">{user.nickname}</span>}
        </div>
        {user ? (
          <Link to="/notifications" className="round-btn" aria-label={unread > 0 ? `お知らせ(未読${unread}件)` : "お知らせ"}>
            <Icon name="bell" size={19} />
            {unread > 0 && <span className="dot-badge" />}
          </Link>
        ) : (
          <Link to="/login" className="btn2 small">
            ログイン
          </Link>
        )}
      </header>

      <div className={practice ? "body home-body practicing" : "body home-body"}>
        {practice && <PracticeSpot onSkip={() => setSkipped(true)} />}
        {user && <NextGameCard />}
        {user && <HomeTodos />}
        {user && <MonthRecord />}
        {games.isPending && <Loading />}
        {games.isError && <p className="alert error">試合を読み込めませんでした。</p>}

        {featured.length > 0 && (
          <section className="stack">
            <div className="section-head">
              <h2 className="section-title">あなたにおすすめ</h2>
              <Link to="/search" className="text-btn small">
                すべて見る
              </Link>
            </div>
            <div className="featured-row">
              {featured.map((g) => (
                <FeaturedGameCard key={g.id} game={g} />
              ))}
            </div>
          </section>
        )}

        {games.isSuccess && featured.length === 0 && (
          <div className="empty-card">
            <div className="empty-icon">
              <Icon name="calendar" size={36} />
            </div>
            <div className="strong">近くの試合がまだありません</div>
            <p className="muted">最初の試合を作って、仲間を集めよう。</p>
            <Link to="/games/new" className="btn">
              <Icon name="plus" size={18} />
              試合を作る
            </Link>
            <Link to="/search" className="text-btn muted">
              条件を変えて探す ›
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
