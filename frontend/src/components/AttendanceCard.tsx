import type { UserProfile } from "../types/api";

/** A player's record, as other players see it when deciding whether to play with them. */
export function AttendanceCard({ title, attendance }: { title: string; attendance: UserProfile["attendance"] }) {
  const rate = attendance.attendance_rate;
  return (
    <div className="card">
      <div className="card-title">{title}</div>
      <dl className="facts">
        <div>
          <dt>出席した試合</dt>
          <dd>{attendance.attended}回</dd>
        </div>
        <div>
          <dt>出席率</dt>
          <dd>{rate === null ? "記録なし" : `${Math.round(rate * 100)}%`}</dd>
        </div>
        <div>
          <dt>ノーショー(無断欠席)</dt>
          <dd>{attendance.no_show}回</dd>
        </div>
        <div>
          <dt>直前キャンセル</dt>
          <dd>{attendance.late_cancel}回</dd>
        </div>
      </dl>
    </div>
  );
}

export function isMinorStudent(studentType: string): boolean {
  return studentType === "JUNIOR_HIGH" || studentType === "HIGH_SCHOOL";
}
