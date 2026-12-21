import { clearAuth, getToken } from "./store.js";
import { showToast } from "./ui.js";

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

function extractMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data === "string") return data;
  if (typeof data.detail === "string") return data.detail;
  if (data.detail && typeof data.detail === "object" && typeof data.detail.detail === "string") {
    return data.detail.detail;
  }
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    return data.detail.map((e) => e.msg || String(e)).join("; ");
  }
  if (typeof data.message === "string") return data.message;
  return fallback;
}

export async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const fetchOptions = { ...options, headers };
  if (fetchOptions.body && typeof fetchOptions.body !== "string" && !(fetchOptions.body instanceof FormData)) {
    fetchOptions.body = JSON.stringify(fetchOptions.body);
  }

  const response = await fetch(path, fetchOptions);
  const contentType = response.headers.get("content-type") || "";
  let data = null;
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  } else {
    const text = await response.text();
    data = text ? { detail: text } : null;
  }

  if (response.status === 401 && !options.skipAuthRedirect) {
    const code = data?.code || data?.detail?.code;
    clearAuth();
    if (code === "SESSION_SUPERSEDED") {
      sessionStorage.setItem("auth_notice", "Your session was ended because you logged in from another device.");
      showToast("Logged in from another device.", "warning");
    }
    if (window.location.pathname !== "/") {
      window.location.href = "/";
    }
    throw new ApiError(extractMessage(data, "Unauthorized"), 401, data);
  }

  if (!response.ok) {
    throw new ApiError(extractMessage(data, `Request failed (${response.status})`), response.status, data);
  }

  return data;
}

export const api = {
  health: () => apiFetch("/api/health", { skipAuthRedirect: true }),

  // Auth
  register: (payload) => apiFetch("/api/auth/register", { method: "POST", body: payload, skipAuthRedirect: true }),
  login: (payload) => apiFetch("/api/auth/login", { method: "POST", body: payload, skipAuthRedirect: true }),
  logout: () => apiFetch("/api/auth/logout", { method: "POST", body: {}, skipAuthRedirect: true }),
  me: () => apiFetch("/api/auth/me"),

  // Student exams
  listExams: () => apiFetch("/api/exams"),
  startExam: (examId, deviceType) =>
    apiFetch(`/api/exams/${encodeURIComponent(examId)}/start`, {
      method: "POST",
      body: { device_type: deviceType },
    }),
  getExamSession: (examId) => apiFetch(`/api/exams/${encodeURIComponent(examId)}/session`),
  heartbeat: (examId) =>
    apiFetch(`/api/exams/${encodeURIComponent(examId)}/heartbeat`, {
      method: "POST",
      body: { client_timestamp: new Date().toISOString() },
    }),
  finishExam: (examId) =>
    apiFetch(`/api/exams/${encodeURIComponent(examId)}/finish`, {
      method: "POST",
      body: {},
    }),

  // Submissions & drafts
  runCode: (payload) => apiFetch("/api/submissions/run", { method: "POST", body: payload }),
  submitCode: (payload) => apiFetch("/api/submissions/submit", { method: "POST", body: payload }),
  getSubmission: (submissionId) => apiFetch(`/api/submissions/${encodeURIComponent(submissionId)}`),
  listExamSubmissions: (examId, problemId = null) => {
    const qs = problemId ? `?problem_id=${encodeURIComponent(problemId)}` : "";
    return apiFetch(`/api/exams/${encodeURIComponent(examId)}/submissions${qs}`);
  },
  saveDraft: (examId, problemId, payload) =>
    apiFetch(`/api/exams/${encodeURIComponent(examId)}/drafts/${encodeURIComponent(problemId)}`, {
      method: "PUT",
      body: payload,
    }),

  // Proctoring
  reportViolation: (payload) => apiFetch("/api/proctoring/violation", { method: "POST", body: payload }),

  // Admin problems
  adminListProblems: () => apiFetch("/api/admin/problems"),
  adminGetProblem: (id) => apiFetch(`/api/admin/problems/${encodeURIComponent(id)}`),
  adminCreateProblem: (payload) => apiFetch("/api/admin/problems", { method: "POST", body: payload }),
  adminUpdateProblem: (id, payload) =>
    apiFetch(`/api/admin/problems/${encodeURIComponent(id)}`, { method: "PUT", body: payload }),
  adminDeleteProblem: (id) => apiFetch(`/api/admin/problems/${encodeURIComponent(id)}`, { method: "DELETE" }),
  adminCreateTestCase: (problemId, payload) =>
    apiFetch(`/api/admin/problems/${encodeURIComponent(problemId)}/test-cases`, { method: "POST", body: payload }),
  adminUpdateTestCase: (problemId, tcId, payload) =>
    apiFetch(
      `/api/admin/problems/${encodeURIComponent(problemId)}/test-cases/${encodeURIComponent(tcId)}`,
      { method: "PUT", body: payload }
    ),
  adminDeleteTestCase: (problemId, tcId) =>
    apiFetch(
      `/api/admin/problems/${encodeURIComponent(problemId)}/test-cases/${encodeURIComponent(tcId)}`,
      { method: "DELETE" }
    ),

  // Admin exams & monitor
  adminListExams: () => apiFetch("/api/admin/exams"),
  adminGetExam: (id) => apiFetch(`/api/admin/exams/${encodeURIComponent(id)}`),
  adminCreateExam: (payload) => apiFetch("/api/admin/exams", { method: "POST", body: payload }),
  adminUpdateExam: (id, payload) =>
    apiFetch(`/api/admin/exams/${encodeURIComponent(id)}`, { method: "PUT", body: payload }),
  adminDeleteExam: (id) => apiFetch(`/api/admin/exams/${encodeURIComponent(id)}`, { method: "DELETE" }),
  adminGetExamResults: (id) => apiFetch(`/api/admin/exams/${encodeURIComponent(id)}/results`),
  adminGetSessionAudit: (sessionId) => apiFetch(`/api/admin/sessions/${encodeURIComponent(sessionId)}/audit`),
  adminUnlockSession: (sessionId, payload) =>
    apiFetch(`/api/admin/sessions/${encodeURIComponent(sessionId)}/unlock`, { method: "POST", body: payload }),
};
