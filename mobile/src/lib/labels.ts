import type { ReportReason, SanctionKind, Attendance, BookingStatus, CancelReason, GameStatus, GameLevel, JoinPolicy, LeaveReason, ParticipationStatus, SkillLevel, AgeGroup } from "../types/api";

export const AGE_GROUP_LABELS: Record<AgeGroup, string> = {
  JUNIOR_HIGH: "中学生",
  HIGH_SCHOOL: "高校生",
  ADULT: "成人",
};

export const SKILL_LEVEL_LABELS: Record<SkillLevel, string> = {
  BEGINNER: "初心者",
  INTERMEDIATE: "中級",
  ADVANCED: "上級",
};

/** Levels a host can pick for a game, in the order the form shows them. */
export const GAME_LEVEL_LABELS: Record<GameLevel, string> = {
  ANY: "レベル不問",
  ...SKILL_LEVEL_LABELS,
};

export const GAME_STATUS_LABELS: Record<GameStatus, string> = {
  OPEN: "募集中",
  CONFIRMED: "成立",
  CANCELLED: "中止",
  FINISHED: "終了",
};

export const CANCEL_REASON_MESSAGES: Record<CancelReason, string> = {
  NOT_ENOUGH_PLAYERS: "開始24時間前までに最少催行人数に達しなかったため、この試合は中止になりました。",
  HOST_WITHDREW: "ホストが退会したため、この試合は中止になりました。",
  HOST_CANCELLED: "ホストがこの試合を中止しました。",
  BOOKING_NOT_MADE: "開始24時間前までに会場の予約が完了しなかったため、この試合は中止になりました。",
};

export const JOIN_POLICY_LABELS: Record<JoinPolicy, string> = {
  FREE: "自由参加(先着順)",
  APPROVAL: "承認制(ホストが選ぶ)",
};

export const BOOKING_STATUS_LABELS: Record<BookingStatus, string> = {
  BOOKED: "予約済み",
  NOT_NEEDED: "予約不要",
  PENDING: "人数が集まり次第予約",
};

export const PARTICIPATION_STATUS_LABELS: Record<ParticipationStatus, string> = {
  JOINED: "参加中",
  WAITLISTED: "キャンセル待ち",
  PENDING: "承認待ち",
  REJECTED: "見送り",
  CANCELLED: "キャンセル済み",
};

export const ATTENDANCE_LABELS: Record<Attendance, string> = {
  ATTENDED: "出席",
  NO_SHOW: "無断欠席",
  LATE_CANCEL: "直前キャンセル",
  LEFT_EARLY: "途中離脱",
  VOID: "不成立(記録なし)",
};

export const LEAVE_REASON_LABELS: Record<LeaveReason, string> = {
  INJURY: "ケガ・体調不良",
  PERSONAL: "個人の事情",
};

export const JOIN_POLICY_SHORT: Record<JoinPolicy, string> = {
  FREE: "自由参加",
  APPROVAL: "承認制",
};

/** Why a player reports another, in the order the report sheet lists them. */
export const REPORT_REASON_LABELS: Record<ReportReason, string> = {
  HARASSMENT: "嫌がらせ・暴言",
  SEXUAL: "性的なメッセージ・行為",
  DANGEROUS_PLAY: "危険なプレー",
  SPAM: "スパム・勧誘",
  INAPPROPRIATE_PROFILE: "不適切なプロフィール",
  OTHER: "その他",
};

export const SANCTION_LABELS: Record<SanctionKind, string> = {
  HOLD: "確認中の制限",
  WARNING: "警告",
  SUSPENSION: "利用停止",
  BAN: "永久停止",
};
