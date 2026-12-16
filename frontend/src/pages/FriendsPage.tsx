import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { openDm } from "../api/chat";
import { Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { useFriends } from "../hooks/useFriends";
import type { Member } from "../types/api";

export function FriendsPage() {
  const f = useFriends();
  const navigate = useNavigate();
  const friendIds = new Set(f.friends.data?.map((u) => u.id));
  const sentIds = new Set(f.requests.data?.outgoing.map((u) => u.id));
  const incoming = f.requests.data?.incoming ?? [];
  const outgoing = f.requests.data?.outgoing ?? [];
  const blocks = f.blocks.data ?? [];
  const message = async (id: number) => navigate(`/messages/${(await openDm(id)).id}`);

  return (
    <Screen title="友達" back="/profile">
      {f.error && <p className="alert error">操作できませんでした。画面を更新してもう一度お試しください。</p>}

      <label className="field">
        友達を探す
        <input
          className="input"
          type="search"
          placeholder="ニックネームで検索"
          value={f.search}
          onChange={(e) => f.setSearch(e.target.value)}
        />
      </label>
      {f.found.data?.length === 0 && <p className="muted">見つかりませんでした。</p>}
      {f.found.data && f.found.data.length > 0 && (
        <ul className="list">
          {f.found.data.map((u) => (
            <UserRow key={u.id} user={u}>
              {friendIds.has(u.id) ? (
                <span className="tag">フレンド</span>
              ) : sentIds.has(u.id) ? (
                <span className="tag gray">申請中</span>
              ) : (
                <button className="btn2 small primary" disabled={f.busy} onClick={() => f.request(u.id)}>
                  申請
                </button>
              )}
            </UserRow>
          ))}
        </ul>
      )}

      {incoming.length > 0 && (
        <section>
          <h2 className="section-title">届いたリクエスト {incoming.length}</h2>
          <ul className="list">
            {incoming.map((u) => (
              <UserRow key={u.id} user={u}>
                <button className="btn2 small primary" disabled={f.busy} onClick={() => f.accept(u.id)}>
                  承認
                </button>
                <button className="btn2 small" disabled={f.busy} onClick={() => f.removeRequest(u.id)}>
                  拒否
                </button>
              </UserRow>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h2 className="section-title">友達 {f.friends.data?.length ?? 0}</h2>
        {f.friends.data?.length === 0 && (
          <p className="muted">まだフレンドがいません。ニックネームで探して申請してみましょう。</p>
        )}
        <ul className="list">
          {f.friends.data?.map((u) => (
            <UserRow key={u.id} user={u}>
              <button className="btn2 small" onClick={() => message(u.id)}>
                メッセージ
              </button>
            </UserRow>
          ))}
        </ul>
      </section>

      {outgoing.length > 0 && (
        <section>
          <h2 className="section-title">申請中 {outgoing.length}</h2>
          <ul className="list">
            {outgoing.map((u) => (
              <UserRow key={u.id} user={u}>
                <button className="btn2 small" disabled={f.busy} onClick={() => f.removeRequest(u.id)}>
                  取り消す
                </button>
              </UserRow>
            ))}
          </ul>
        </section>
      )}

      <Link to="/search?friends=1" className="card soft">
        <div className="card-title">友達の試合</div>
        <p className="muted">友達が作成・参加している試合をホームでまとめて見られます。</p>
      </Link>

      {blocks.length > 0 && (
        <section>
          <h2 className="section-title">ブロック中 {blocks.length}</h2>
          <ul className="list">
            {blocks.map((u) => (
              <li key={u.id} className="list-row">
                <Avatar person={u} />
                <span className="grow">{u.nickname}</span>
                <button className="btn2 small" disabled={f.busy} onClick={() => f.unblock(u.id)}>
                  解除
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Screen>
  );
}

function UserRow({ user, children }: { user: Member; children: ReactNode }) {
  return (
    <li className="list-row">
      <Link to={`/users/${user.id}`} className="row grow plain-link">
        <Avatar person={user} />
        <span className="grow">{user.nickname}</span>
      </Link>
      {children}
    </li>
  );
}
