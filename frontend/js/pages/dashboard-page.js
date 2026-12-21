import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getToken, setAuth } from "../core/store.js";
import { escapeHtml, formatDateTime, getSessionStatusBadge, showToast } from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const navbarRoot = document.getElementById("navbar-root");
const grid = document.getElementById("exams-grid");
const filterTabs = document.querySelectorAll(".filter-tab");

let exams = [];
let activeFilter = "all";

function filterExams(list) {
  if (activeFilter === "available") {
    return list.filter(
      (e) =>
        e.my_session_status === "in_progress" ||
        (e.availability_state === "open" && e.my_session_status === "not_started")
    );
  }
  if (activeFilter === "upcoming") {
    return list.filter((e) => e.availability_state === "upcoming" && e.my_session_status === "not_started");
  }
  if (activeFilter === "completed") {
    return list.filter((e) => ["submitted", "locked_violation", "expired"].includes(e.my_session_status));
  }
  return list;
}

function renderAction(exam) {
  const s = exam.my_session_status;
  if (s === "in_progress") {
    return `<a class="btn btn-primary btn-sm" href="/exam/${encodeURIComponent(exam.id)}">Resume Exam</a>`;
  }
  if (["submitted", "locked_violation", "expired"].includes(s)) {
    return `<a class="btn btn-sm" href="/exam/${encodeURIComponent(exam.id)}/summary">View Summary</a>`;
  }
  if (exam.availability_state === "open") {
    return `<a class="btn btn-primary btn-sm" href="/exam/${encodeURIComponent(exam.id)}/instructions">Start Exam</a>`;
  }
  if (exam.availability_state === "upcoming") {
    return `<button type="button" class="btn btn-sm" disabled>Not Open Yet</button>`;
  }
  return `<button type="button" class="btn btn-sm" disabled>Window Closed</button>`;
}

function render() {
  const filtered = filterExams(exams);
  if (filtered.length === 0) {
    grid.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;">No exams match this filter.</div>`;
    return;
  }

  grid.innerHTML = filtered
    .map((exam) => {
      const statusBadge =
        exam.my_session_status !== "not_started"
          ? getSessionStatusBadge(exam.my_session_status)
          : exam.availability_state === "open"
          ? { label: "Open", cls: "badge-success" }
          : exam.availability_state === "upcoming"
          ? { label: "Upcoming", cls: "badge-info" }
          : { label: "Closed", cls: "badge-neutral" };

      const scoreText =
        exam.my_score !== null && exam.my_score !== undefined
          ? `${exam.my_score} / ${exam.total_points} pts`
          : exam.my_session_status !== "not_started" && !exam.show_results_after_submit
          ? "Score withheld"
          : `${exam.total_points} pts`;

      return `
        <article class="exam-card">
          <div class="exam-card-head">
            <div>
              <h2 class="exam-card-title">${escapeHtml(exam.title)}</h2>
              <p class="exam-card-desc">${escapeHtml(exam.description || "Coding assessment")}</p>
            </div>
            <span class="badge ${statusBadge.cls}">${escapeHtml(statusBadge.label)}</span>
          </div>
          <div class="exam-meta-grid">
            <div class="exam-meta-item">Duration<strong class="tabular">${exam.duration_minutes} mins</strong></div>
            <div class="exam-meta-item">Problems<strong class="tabular">${exam.problem_count}</strong></div>
            <div class="exam-meta-item">Opens<strong>${escapeHtml(formatDateTime(exam.window_start))}</strong></div>
            <div class="exam-meta-item">Closes<strong>${escapeHtml(formatDateTime(exam.window_end))}</strong></div>
          </div>
          <div class="exam-card-footer">
            <span class="badge badge-neutral tabular">${escapeHtml(scoreText)}</span>
            ${renderAction(exam)}
          </div>
        </article>
      `;
    })
    .join("");
}

filterTabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    activeFilter = tab.dataset.filter;
    filterTabs.forEach((t) => t.classList.toggle("active", t === tab));
    render();
  });
});

async function init() {
  try {
    const user = await api.me();
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: user.role === "admin" ? "admin" : "student", active: "dashboard" });
    const data = await api.listExams();
    exams = data.exams || [];
    render();
  } catch (err) {
    showToast(err.message || "Failed to load exams.", "error");
    grid.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;">Could not load exams.</div>`;
  }
}

init();
