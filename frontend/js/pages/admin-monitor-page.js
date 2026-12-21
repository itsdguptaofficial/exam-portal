import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getToken, setAuth } from "../core/store.js";
import {
  escapeHtml,
  extractAdminExamIdFromPath,
  formatDateTime,
  getSessionStatusBadge,
  getVerdictBadgeClass,
  openModal,
  showToast,
} from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const examId = extractAdminExamIdFromPath();
const navbarRoot = document.getElementById("navbar-root");
const titleEl = document.getElementById("exam-title");
const subtitleEl = document.getElementById("exam-subtitle");
const tbody = document.getElementById("results-tbody");
const refreshBtn = document.getElementById("refresh-btn");
const autoToggle = document.getElementById("auto-refresh-toggle");

let refreshTimer = null;

async function refreshResults() {
  try {
    const data = await api.adminGetExamResults(examId);
    titleEl.textContent = data.exam_title || "Exam Monitor";
    subtitleEl.textContent = `Max score: ${data.max_possible_score} pts · Violation lock threshold: ${data.max_violation_score}`;
    const rows = data.sessions || [];
    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No students have started this exam yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map((r) => {
        const st = getSessionStatusBadge(r.status);
        const vioCls = r.violation_score >= Math.max(1, data.max_violation_score * 0.6) ? "badge-danger" : "badge-neutral";
        return `
          <tr>
            <td>
              <div style="font-weight:600;">${escapeHtml(r.full_name)}</div>
              <div style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(r.username)}</div>
            </td>
            <td><span class="badge ${st.cls}">${escapeHtml(st.label)}</span></td>
            <td><span class="badge badge-neutral">${escapeHtml(r.device_type)}</span></td>
            <td class="tabular"><strong>${r.total_score}</strong> / ${data.max_possible_score}</td>
            <td><span class="badge ${vioCls} tabular">${r.violation_score} (${r.violation_count})</span></td>
            <td class="tabular">${r.submission_count}</td>
            <td style="font-size:0.8rem;">${escapeHtml(formatDateTime(r.started_at))}</td>
            <td><button type="button" class="btn btn-sm" data-sid="${escapeHtml(r.session_id)}">Inspect</button></td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("button[data-sid]").forEach((btn) => {
      btn.addEventListener("click", () => openAuditModal(btn.dataset.sid));
    });
  } catch (err) {
    showToast(err.message || "Failed to load results.", "error");
  }
}

async function openAuditModal(sessionId) {
  try {
    const audit = await api.adminGetSessionAudit(sessionId);
    const { session, student, submissions, violations } = audit;
    const container = document.createElement("div");

    const vioHtml =
      violations.length === 0
        ? `<div style="color:var(--text-muted);font-size:0.85rem;">No violations recorded.</div>`
        : `<div class="timeline">${violations
            .map(
              (v) => `
              <div class="timeline-item">
                <div>
                  <strong>${escapeHtml(v.event_type)}</strong> (+${v.weight_applied} → ${v.resulting_score})
                </div>
                <span style="color:var(--text-muted);">${escapeHtml(formatDateTime(v.created_at))}</span>
              </div>
            `
            )
            .join("")}</div>`;

    const subHtml =
      submissions.length === 0
        ? `<div style="color:var(--text-muted);font-size:0.85rem;">No submissions yet.</div>`
        : submissions
            .map(
              (s) => `
              <details class="submission-details">
                <summary>
                  <span style="display:flex;align-items:center;gap:0.5rem;">
                    <span class="badge ${getVerdictBadgeClass(s.verdict)}">${escapeHtml(s.verdict)}</span>
                    <span>${escapeHtml(s.mode)} · ${escapeHtml(s.language)} · ${s.passed_tests}/${s.total_tests}</span>
                  </span>
                  <span style="color:var(--text-muted);">${escapeHtml(formatDateTime(s.created_at))}</span>
                </summary>
                <pre><code>${escapeHtml(s.source_code)}</code></pre>
              </details>
            `
            )
            .join("");

    container.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:0.6rem;margin-bottom:1rem;font-size:0.8rem;color:var(--text-secondary);">
        <div><strong style="color:var(--text-primary);">Student:</strong> ${escapeHtml(student.full_name)} (${escapeHtml(student.username)})</div>
        <div><strong style="color:var(--text-primary);">Status:</strong> ${escapeHtml(session.status)}</div>
        <div><strong style="color:var(--text-primary);">IP:</strong> ${escapeHtml(session.ip_address)}</div>
        <div><strong style="color:var(--text-primary);">Device:</strong> ${escapeHtml(session.device_type)}</div>
        <div><strong style="color:var(--text-primary);">Ends At:</strong> ${escapeHtml(formatDateTime(session.ends_at))}</div>
        <div><strong style="color:var(--text-primary);">Violations:</strong> ${session.violation_score}</div>
      </div>

      <div class="section-divider" style="margin-top:0.5rem;">
        <h3 style="margin:0 0 0.6rem;font-size:0.95rem;">Unlock / Extend Time</h3>
        <form id="unlock-form" class="form-row" style="align-items:end;">
          <div class="form-group" style="margin-bottom:0;">
            <label class="form-label">Extra Minutes</label>
            <input class="form-input" type="number" name="extra_minutes" min="0" max="240" value="10" />
          </div>
          <div class="form-group" style="margin-bottom:0;">
            <label class="form-label">Reason</label>
            <input class="form-input" type="text" name="reason" placeholder="Verified accidental switch" />
          </div>
        </form>
        <div style="display:flex;align-items:center;justify-content:space-between;margin-top:0.65rem;flex-wrap:wrap;gap:0.5rem;">
          <label class="checkbox-row">
            <input type="checkbox" id="reset-vio-check" checked />
            <span>Reset violation score to 0</span>
          </label>
          <button type="button" class="btn btn-primary btn-sm" id="unlock-submit-btn">Unlock &amp; Extend</button>
        </div>
      </div>

      <div class="section-divider">
        <h3 style="margin:0 0 0.6rem;font-size:0.95rem;">Violation Timeline (${violations.length})</h3>
        ${vioHtml}
      </div>

      <div class="section-divider">
        <h3 style="margin:0 0 0.6rem;font-size:0.95rem;">Submission History (${submissions.length})</h3>
        ${subHtml}
      </div>
    `;

    const modal = openModal({
      title: `Session Audit — ${student.username}`,
      bodyNode: container,
      wide: true,
    });

    container.querySelector("#unlock-submit-btn")?.addEventListener("click", async () => {
      const form = container.querySelector("#unlock-form");
      const extra_minutes = Number(form.elements.extra_minutes.value || 0);
      const reason = String(form.elements.reason.value || "").trim();
      const reset_violations = container.querySelector("#reset-vio-check").checked;
      try {
        await api.adminUnlockSession(sessionId, { extra_minutes, reset_violations, reason });
        showToast("Session unlocked and updated.", "success");
        modal.close();
        await refreshResults();
      } catch (err) {
        showToast(err.message || "Could not unlock session.", "error");
      }
    });
  } catch (err) {
    showToast(err.message || "Failed to load audit.", "error");
  }
}

function setupAutoRefresh() {
  if (refreshTimer) window.clearInterval(refreshTimer);
  if (autoToggle.checked) {
    refreshTimer = window.setInterval(refreshResults, 10000);
  }
}

autoToggle.addEventListener("change", setupAutoRefresh);
refreshBtn.addEventListener("click", refreshResults);

async function init() {
  try {
    const user = await api.me();
    if (user.role !== "admin") {
      window.location.href = "/dashboard";
      return;
    }
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: "admin", active: "exams" });
    await refreshResults();
    setupAutoRefresh();
  } catch (err) {
    showToast(err.message || "Failed to initialize monitor.", "error");
  }
}

init();
