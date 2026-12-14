import { Link } from "react-router";
import { useFriends } from "../hooks/useFriends";
import type { Member } from "../types/api";

export function FriendsPage() {
  const f = useFriends();
  const friendIds = new Set(f.friends.data?.map((u) => u.id));
  const sentIds = new Set(f.requests.data?.outgoing.map((u) => u.id));
  const incoming = f.requests.data?.incoming ?? [];
  const outgoing = f.requests.data?.outgoing ?? [];

  return (
    <section className="card">
      {f.error && <p className="error">操作できませんでした。画面を更新してもう一度お試しください。</p>}

      {incoming.length > 0 && (
        <>
          <h2>届いたフレンド申請({incoming.length})</h2>
          <ul className="requests">
            {incoming.map((u) => (
              <UserRow key={u.id} user={u}>
                <button className="primary" disabled={f.busy} onClick={() => f.accept(u.id)}>
                  承認
                </button>
                <button className="secondary" disabled={f.busy} onClick={() => f.removeRequest(u.id)}>
                  見送る
                </button>
              </UserRow>
            ))}
          </ul>
        </>
      )}

      <h2>フレンド({f.friends.data?.length ?? 0})</h2>
      {f.friends.data?.length === 0 && (
        <p className="muted">まだフレンドがいません。ニックネームで探して申請してみましょう。</p>
      )}
      <ul className="requests">
        {f.friends.data?.map((u) => (
          <UserRow key={u.id} user={u}>
            <button className="secondary" disabled={f.busy} onClick={() => f.unfriend(u.id)}>
              解除
            </button>
          </UserRow>
        ))}
      </ul>

      <h2>ユーザーを探す</h2>
      <div className="form">
        <input
          type="search"
          aria-label="ニックネーム"
          placeholder="ニックネームで検索"
          value={f.search}
          onChange={(e) => f.setSearch(e.target.value)}
        />
      </div>
      {f.found.data?.length === 0 && <p className="muted">見つかりませんでした。</p>}
      <ul className="requests">
        {f.found.data?.map((u) => (
          <UserRow key={u.id} user={u}>
            {friendIds.has(u.id) ? (
              <span className="badge">フレンド</span>
            ) : sentIds.has(u.id) ? (
              <span className="badge pending">申請中</span>
            ) : (
              <button className="secondary" disabled={f.busy} onClick={() => f.request(u.id)}>
                フレンド申請
              </button>
            )}
          </UserRow>
        ))}
      </ul>

      {outgoing.length > 0 && (
        <>
          <h2>申請中({outgoing.length})</h2>
          <ul className="requests">
            {outgoing.map((u) => (
              <UserRow key={u.id} user={u}>
                <button className="secondary" disabled={f.busy} onClick={() => f.removeRequest(u.id)}>
                  取り消す
                </button>
              </UserRow>
            ))}
          </ul>
        </>
      )}

      {f.blocks.data && f.blocks.data.length > 0 && (
        <>
          <h2>ブロック中({f.blocks.data.length})</h2>
          <ul className="requests">
            {f.blocks.data.map((u) => (
              <li key={u.id}>
                <span>{u.nickname}</span>
                <span className="actions">
                  <button className="secondary" disabled={f.busy} onClick={() => f.unblock(u.id)}>
                    ブロック解除
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function UserRow({ user, children }: { user: Member; children: React.ReactNode }) {
  return (
    <li>
      <Link to={`/users/${user.id}`}>{user.nickname}</Link>
      <span className="actions">{children}</span>
    </li>
  );
}
