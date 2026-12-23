import type { CaseSummary, Decision, ReportCase, ReportInput, Restriction, Sanction } from "../types/api";
import { apiGet, apiPost } from "./client";

export const createReport = (input: ReportInput) => apiPost<void>("/reports", input);
export const getMyRestriction = () => apiGet<Restriction>("/users/me/restriction");

// Admin only (404 for everyone else).
export const listReportCases = () => apiGet<CaseSummary[]>("/admin/reports");
export const getReportCase = (userId: number) => apiGet<ReportCase>(`/admin/reports/users/${userId}`);
export const decideReportCase = (userId: number, decision: Decision) =>
  apiPost<Sanction | null>(`/admin/reports/users/${userId}/decision`, decision);
export const liftRestriction = (userId: number) => apiPost<void>(`/admin/users/${userId}/lift`);
