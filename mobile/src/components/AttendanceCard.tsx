import type { UserProfile } from "../types/api";
import { Card, Facts } from "../ui/kit";

/** A player's record, as other players see it when deciding whether to play with them. */
export function AttendanceCard({ title, attendance }: { title: string; attendance: UserProfile["attendance"] }) {
  const rate = attendance.attendance_rate;
  // Every game with a result: attended, no-show or cancelled close to the start.
  const counted = attendance.attended + attendance.no_show + attendance.late_cancel + attendance.left_early;
  return (
    <Card title={title}>
      <Facts
        rows={[
          ["出席した試合", counted === 0 ? "まだありません" : `${counted}試合中 ${attendance.attended}回`],
          ["出席率", rate === null ? "—" : `${Math.round(rate * 100)}%`],
        ]}
      />
    </Card>
  );
}

export function isMinorStudent(ageGroup: string): boolean {
  return ageGroup === "JUNIOR_HIGH" || ageGroup === "HIGH_SCHOOL";
}
