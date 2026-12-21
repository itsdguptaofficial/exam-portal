import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getToken, setAuth } from "../core/store.js";
import { escapeHtml, extractExamIdFromPath, formatDateTime } from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const examId = extractExamIdFromPath();
const navbarRoot = document.getElementById("navbar-root");
const bannerRoot = document.getElementById("banner-root");
const statsEl = document.getElementById("summary-stats");
const breakdownBody = document.getElementById("breakdown-body");
const errorBox = document.getElementById("error-box");

function renderBanner(examTitle, status) {
  let heading = "Submitted Successfully";
  let note = "Your answers have been recorded.";
  if (status === "locked_violation") {
    heading = "Exam Auto-Locked Due to Violations";
    note = "Your session exceeded the violation threshold. Contact your instructor if you believe this was an error.";
  } else if (status === "expired") {
    heading = "Time Expired";
    note = "The exam window ended and your best submissions were finalized automatically.";
  }
  bannerRoot.innerHTML = `
    <div class="summary-banner ${escapeHtml(status)}">
      <h1>${escapeHtml(heading)}</h1>
      <p>${escapeHtml(examTitle)} — ${escapeHtml(note)}</p>
    </div>
  `;
}

async function init() {
  try {
    const user = await api.me();
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: "student", active: "dashboard" });

    const data = await api.getExamSession(examId);
    const { session, exam, problems } = data;
    renderBanner(exam.title, session.status);

    const scoreValue = exam.show_results_after_submit
      ? `${session.total_score ?? 0} / ${session.max_possible_score}`
      : "Withheld by instructor";

    statsEl.innerHTML = `
      <div class="info-kv"><span>Total Score</span><strong class="tabular">${escapeHtml(scoreValue)}</strong></div>
      <div class="info-kv"><span>Violations</span><strong class="tabular">${session.violation_score} / ${exam.max_violation_score}</strong></div>
      <div class="info-kv"><span>Submitted At</span><strong style="font-size:0.95rem;">${escapeHtml(formatDateTime(session.submitted_at))}</strong></div>
    `;

    breakdownBody.innerHTML = (problems || [])
      .map((p) => {
        const scoreCell = exam.show_results_after_submit
          ? `${p.earned_points} / ${p.points}`
          : "Hidden";
        return `
          <tr>
            <td>${escapeHtml(p.title)}</td>
            <td><span class="badge badge-neutral">${escapeHtml(p.difficulty)}</span></td>
            <td class="tabular">${escapeHtml(scoreCell)}</td>
          </tr>
        `;
      })
      .join("");
  } catch (err) {
    errorBox.textContent = err.message || "Could not load summary.";
    errorBox.classList.remove("hidden");
  }
}

init();
