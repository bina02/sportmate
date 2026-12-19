import type { UserProfile } from "../types/api";

/** A player's record, as other players see it when deciding whether to play with them. */
export function AttendanceCard({ title, attendance }: { title: string; attendance: UserProfile["attendance"] }) {
  const rate = attendance.attendance_rate;
  // Every game with a result: attended, no-show or cancelled close to the start.
  const counted = attendance.attended + attendance.no_show + attendance.late_cancel + attendance.left_early;
  return (
    <div className="card">
      <div className="card-title">{title}</div>
      <dl className="facts">
        <div>
          <dt>出席した試合</dt>
          <dd>{counted === 0 ? "まだありません" : `${counted}試合中 ${attendance.attended}回`}</dd>
        </div>
        <div>
          <dt>出席率</dt>
          <dd>{rate === null ? "—" : `${Math.round(rate * 100)}%`}</dd>
        </div>
      </dl>
    </div>
  );
}

export function isMinorStudent(ageGroup: string): boolean {
  return ageGroup === "JUNIOR_HIGH" || ageGroup === "HIGH_SCHOOL";
}
