import type { SkillLevel, StudentType } from "./types/api";

export const STUDENT_TYPE_LABELS: Record<StudentType, string> = {
  NONE: "学生ではない",
  JUNIOR_HIGH: "中学生",
  HIGH_SCHOOL: "高校生",
  UNIVERSITY: "大学生・専門学生",
};

export const SKILL_LEVEL_LABELS: Record<SkillLevel, string> = {
  BEGINNER: "初心者",
  INTERMEDIATE: "中級",
  ADVANCED: "上級",
};
