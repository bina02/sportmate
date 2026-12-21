import { Link } from "react-router";
import type { useParticipation } from "../../hooks/useParticipation";
import type { GameDetail, Participation } from "../../types/api";
import { Avatar } from "../ui/Avatar";
import { RemovePlayer } from "./RemovePlayer";

/** The host's inbox: pending requests and, for approval games, the waitlist. */
export function HostRequests({ game, p, open }: { game: GameDetail; p: ReturnType<typeof useParticipation>; open: boolean }) {
  const roster = p.roster.data;
  if (!roster) return null;
  const pending = groupRequests(roster.pending ?? []);
  const waitlist = groupRequests(roster.waitlist ?? []);
  // Seated players asking to bring more guests: always the host's call.
  const moreGuests = roster.joined.filter((m) => m.requested_guest_count != null);
  if (pending.length === 0 && waitlist.length === 0 && moreGuests.length === 0) return null;

  return (
    <>
      {moreGuests.length > 0 && (
        <section className="stack">
          <h3 className="section-title">同行者の追加申請 {moreGuests.length}件</h3>
          {moreGuests.map((m) => (
            <div key={m.id} className="card">
              <div className="row">
                <Avatar person={m.user} />
                <span className="grow">
                  <strong>{m.user.nickname}</strong>
                  <span className="muted">
                    {" "}
                    同行者 +{m.guest_count}人 → +{m.requested_guest_count}人(あと{m.requested_guest_count! - m.guest_count}枠)
                  </span>
                </span>
              </div>
              <div className="row">
                <button className="btn2 primary grow" disabled={!open || p.busy} onClick={() => p.approveGuests(m.id)}>
                  承認
                </button>
                <button className="btn2 grow" disabled={!open || p.busy} onClick={() => p.rejectGuests(m.id)}>
                  見送る
                </button>
              </div>
            </div>
          ))}
        </section>
      )}
      {pending.length > 0 && (
        <section className="stack">
          <h3 className="section-title">参加申し込み {roster.pending_count}件</h3>
          {pending.map((members) => (
            <div key={members[0].id} className="card">
              <RequestRow members={members} />
              <div className="row">
                <button className="btn2 primary grow" disabled={!open || p.busy} onClick={() => p.approve(members[0].id)}>
                  承認
                </button>
                <button className="btn2 grow" disabled={!open || p.busy} onClick={() => p.reject(members[0].id)}>
                  見送る
                </button>
              </div>
            </div>
          ))}
          {(roster.pending?.length ?? 0) < roster.pending_count && (
            <p className="muted">先に届いた{roster.pending?.length}件を表示しています。</p>
          )}
          <p className="muted">プロフィールの出席率を見て承認するか決められます。</p>
        </section>
      )}
      {waitlist.length > 0 && (
        <section className="stack">
          <h3 className="section-title">キャンセル待ち {waitlist.length}組</h3>
          {waitlist.map((members, i) => (
            <div key={members[0].id} className="card">
              <div className="row">
                <span className="tag warn">{i + 1}番</span>
                <RequestRow members={members} />
              </div>
              {members.some((m) => m.offer_expires_at) && <span className="muted">空き枠を案内中</span>}
              {open &&
                members.map((m) => (
                  <div key={m.id} className="row between">
                    <span className="muted">{m.user.nickname}</span>
                    <RemovePlayer nickname={m.user.nickname} busy={p.busy} onRemove={() => p.remove(m.id)} />
                  </div>
                ))}
              {/* Approval games have no automatic order: the host picks who gets a free seat. */}
              {game.join_policy === "APPROVAL" && open && game.remaining >= members.length && (
                <button className="btn2 primary" disabled={p.busy} onClick={() => p.approve(members[0].id)}>
                  承認して参加確定
                </button>
              )}
            </div>
          ))}
          {(roster.waitlist?.length ?? 0) < roster.waitlist_count && (
            <p className="muted">
              キャンセル待ち{roster.waitlist_count}人のうち、先頭の{roster.waitlist?.length}人を表示しています。
            </p>
          )}
        </section>
      )}
    </>
  );
}

function RequestRow({ members }: { members: Participation[] }) {
  return (
    <div className="row grow">
      <Avatar person={members[0].user} />
      <div className="grow">
        <Link to={`/users/${members[0].user.id}`} className="strong plain-link">
          {members.map((m) => m.user.nickname).join("、")}
        </Link>
        {members.length > 1 && <div className="muted">{members.length}人で申し込み</div>}
        {members.some((m) => m.guest_count > 0) && (
          <div className="muted">
            同行者 +{members.reduce((sum, m) => sum + m.guest_count, 0)}人(アプリ未登録)・
            {members.reduce((sum, m) => sum + 1 + m.guest_count, 0)}枠
          </div>
        )}
        {members.some((m) => m.confirm_by) && <div className="muted">友達の参加確認待ち</div>}
      </div>
    </div>
  );
}

/** People who applied together are answered together, so show them as one row. */
function groupRequests(rows: Participation[]): Participation[][] {
  const groups = new Map<string, Participation[]>();
  for (const row of rows) {
    const key = row.group_id ?? `single-${row.id}`;
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  return [...groups.values()];
}
