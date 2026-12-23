import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { decideReportCase, getReportCase, listReportCases, liftRestriction } from "../api/reports";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { useAuth } from "../hooks/useAuth";
import { REPORT_REASON_LABELS, SANCTION_LABELS } from "../labels";
import { formatDayTime } from "../time";
import type { CaseSummary, Decision, ReportCase, ReportRecord } from "../types/api";

const SUSPENSION_DAYS = 7;

/** 通報: players with open reports; tapping one opens their reports and the four decisions. */
export function AdminReportsPage() {
  const { user } = useAuth();
  const cases = useQuery({ queryKey: ["admin-reports"], queryFn: listReportCases, enabled: !!user?.is_admin });
  // The picked player is in the URL (?user=12), so the back button returns to the list.
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const picked = params.get("user") ? Number(params.get("user")) : null;
  const setPicked = (id: number | null) => navigate(id === null ? "/admin/reports" : `/admin/reports?user=${id}`);
  if (!user?.is_admin) return <Navigate to="/" replace />;

  const list = cases.data ?? [];
  if (picked !== null) {
    return (
      <Screen title="通報" back="/admin/reports">
        <CaseDetail userId={picked} onDecided={() => setPicked(null)} />
      </Screen>
    );
  }
  return (
    <Screen title="通報" back="/settings">
      {cases.isLoading && <Loading />}
      {cases.data && list.length === 0 && <p className="empty">未対応の通報はありません。</p>}
      <ul className="case-list">
        {list.map((c) => (
          <li key={c.user.id}>
            <CaseItem summary={c} onPick={() => setPicked(c.user.id)} />
          </li>
        ))}
      </ul>
    </Screen>
  );
}

function CaseItem({ summary: c, onPick }: { summary: CaseSummary; onPick: () => void }) {
  return (
    <button className="case-item" onClick={onPick}>
      <Avatar person={c.user} size="sm" />
      <span className="grow">
        <span className="card-title ellipsis">{c.user.nickname}</span>
        <span className="muted small ellipsis">
          {c.open_reports}件・{c.reasons.map((r) => REPORT_REASON_LABELS[r]).join("・")}
        </span>
      </span>
      {c.urgent ? <span className="tag danger">至急</span> : c.held && <span className="tag warn">制限中</span>}
    </button>
  );
}

function CaseDetail({ userId, onDecided }: { userId: number; onDecided: () => void }) {
  const queryClient = useQueryClient();
  const detail = useQuery({ queryKey: ["admin-report", userId], queryFn: () => getReportCase(userId) });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["admin-reports"] });
    queryClient.invalidateQueries({ queryKey: ["admin-report", userId] });
  };
  const decide = useMutation({
    mutationFn: (decision: Decision) => decideReportCase(userId, decision),
    onSuccess: () => {
      refresh();
      onDecided();
    },
  });
  const lift = useMutation({ mutationFn: () => liftRestriction(userId), onSuccess: refresh });
  const c = detail.data;
  if (!c) return <Loading />;

  const open = c.reports.filter((r) => r.status === "OPEN");
  const reporters = new Set(open.map((r) => r.reporter?.id)).size;
  return (
    <section className="stack">
      <div className="row">
        <Avatar person={c.user} />
        <div>
          <div className="card-title">{c.user.nickname}</div>
          <div className="muted small">
            {reporters}人が通報{restrictionLine(c)}
          </div>
        </div>
      </div>
      {open.map((r) => (
        <ReportCard key={r.id} report={r} />
      ))}
      {open.length > 0 && (
        <div className="decision-bar">
          <button className="btn2" disabled={decide.isPending} onClick={() => decide.mutate({ action: "DISMISS" })}>
            問題なし
          </button>
          <button className="btn2" disabled={decide.isPending} onClick={() => decide.mutate({ action: "WARNING" })}>
            警告
          </button>
          <button
            className="btn2 suspend"
            disabled={decide.isPending}
            onClick={() => decide.mutate({ action: "SUSPENSION", days: SUSPENSION_DAYS })}
          >
            {SUSPENSION_DAYS}日停止
          </button>
          <button className="btn2 ban" disabled={decide.isPending} onClick={() => decide.mutate({ action: "BAN" })}>
            永久停止
          </button>
        </div>
      )}
      {decide.isError && <p className="alert error">保存できませんでした。もう一度お試しください。</p>}
      {open.length === 0 && c.restriction.restricted && (
        <button className="btn2" disabled={lift.isPending} onClick={() => lift.mutate()}>
          制限を解除する
        </button>
      )}
      {c.sanctions.length > 0 && (
        <p className="muted small">
          これまで: {c.sanctions.map((s) => `${SANCTION_LABELS[s.kind]}(${formatDayTime(s.created_at)})`).join("、")}
        </p>
      )}
    </section>
  );
}

function restrictionLine(c: ReportCase): string {
  const r = c.restriction;
  if (!r.restricted || !r.kind) return "";
  if (r.kind === "HOLD") return "・自動で制限中";
  return r.ends_at ? `・${formatDayTime(r.ends_at)}まで${SANCTION_LABELS[r.kind]}` : `・${SANCTION_LABELS[r.kind]}`;
}

function ReportCard({ report: r }: { report: ReportRecord }) {
  return (
    <div className="card">
      <div className="muted small">
        {r.reporter?.nickname ?? "退会したユーザー"}・{formatDayTime(r.created_at)}・{REPORT_REASON_LABELS[r.reason]}
        {r.game && `・${r.game.title}`}
      </div>
      {r.note && <p>{r.note}</p>}
      {r.messages.length > 0 && (
        <div className="report-quote">
          {r.messages.map((m) => (
            <span key={m.id} className={m.reported ? "hit" : "context"}>
              {m.sender_nickname}: {m.body}
            </span>
          ))}
        </div>
      )}
      {r.reason === "INAPPROPRIATE_PROFILE" && (
        <p className="muted small">
          通報時のプロフィール: {r.profile_snapshot.nickname}「{r.profile_snapshot.bio ?? ""}」
        </p>
      )}
    </div>
  );
}
