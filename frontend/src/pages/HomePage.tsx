import { useState } from "react";
import { Link } from "react-router";
import { FeaturedGameCard, GameCard } from "../components/GameCard";
import { PracticeSpot } from "../components/practice/PracticeSpot";
import { Loading } from "../components/layout/Screen";
import { AppLogo } from "../components/ui/AppLogo";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useGameSearch } from "../hooks/useGameSearch";
import { useUnreadNotificationCount } from "../hooks/useNotifications";
import { useReferenceData } from "../hooks/useReferenceData";
import { practicePending } from "../tutorial";

/** Home: games picked from the sports you play, then this week's games by sport. */
export function HomePage() {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const unread = useUnreadNotificationCount();
  const { games } = useGameSearch();
  const mine = new Set(user?.sports.map((s) => s.sport) ?? []);
  const [sport, setSport] = useState("");
  // A new player starts with the practice game, until they play or skip it.
  const [skipped, setSkipped] = useState(false);
  const practice = !!user && !skipped && practicePending();

  const all = games.data ?? [];
  const open = all.filter((g) => g.remaining > 0 && g.status !== "CANCELLED" && g.status !== "FINISHED");
  // Your sports first; if none of them has a game, the soonest open games.
  const picked = open.filter((g) => mine.has(g.sport.code));
  const featured = (picked.length > 0 ? picked : open).slice(0, 5);
  // Every game in the next 7 days, featured ones too, so the list never looks emptier than it is.
  const week = Date.now() + 7 * 24 * 3_600_000;
  const thisWeek = all.filter((g) => new Date(g.starts_at).getTime() < week);
  const list = thisWeek.filter((g) => !sport || g.sport.code === sport);
  // A chip for each sport with a game this week, yours first, plus the rest of yours.
  const weekSports = new Set(thisWeek.map((g) => g.sport.code));
  const chips = [
    ...sports.filter((s) => mine.has(s.code)),
    ...sports.filter((s) => !mine.has(s.code) && weekSports.has(s.code)),
  ];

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
        <div className="grow greeting">
          {user && (
            <>
              <small>{greeting()}</small>
              <span className="ellipsis">{user.nickname}さん 👋</span>
            </>
          )}
        </div>
        <Link to="/search" className="round-btn" aria-label="さがす">
          <Icon name="search" size={19} />
        </Link>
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

        <section className="stack">
          <div className="section-head">
            <h2 className="section-title">今週の試合</h2>
            <Link to="/search" className="text-btn small">
              もっと探す
            </Link>
          </div>
          {chips.length > 0 && (
            <div className="chips" role="group" aria-label="種目">
              <button className="chip" aria-pressed={sport === ""} onClick={() => setSport("")}>
                すべて
              </button>
              {chips.map((s) => (
                <button key={s.code} className="chip" aria-pressed={sport === s.code} onClick={() => setSport(s.code)}>
                  {s.name}
                </button>
              ))}
            </div>
          )}
          {list.map((g) => (
            <GameCard key={g.id} game={g} />
          ))}
          {games.isSuccess && list.length === 0 && featured.length === 0 && (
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
        </section>
      </div>
    </div>
  );
}

function greeting() {
  const hour = Number(new Intl.DateTimeFormat("en-US", { hour: "numeric", hourCycle: "h23", timeZone: "Asia/Tokyo" }).format(new Date()));
  if (hour >= 5 && hour < 11) return "おはようございます";
  if (hour >= 11 && hour < 18) return "こんにちは";
  return "こんばんは";
}
