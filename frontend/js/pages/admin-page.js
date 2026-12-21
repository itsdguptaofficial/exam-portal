import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getToken, setAuth } from "../core/store.js";
import {
  escapeHtml,
  formatDateTime,
  localDateTimeInputToIso,
  openModal,
  showToast,
  toLocalDateTimeInput,
} from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const navbarRoot = document.getElementById("navbar-root");
const healthStrip = document.getElementById("health-strip");
const tbody = document.getElementById("exams-tbody");
const newExamBtn = document.getElementById("new-exam-btn");

let exams = [];
let allProblems = [];

function renderHealth(h) {
  const dockerOk = Boolean(h.docker_ready);
  healthStrip.innerHTML = `
    <span class="health-item"><span class="health-dot ok"></span> API Online</span>
    <span class="health-item"><span class="health-dot ${dockerOk ? "ok" : "warn"}"></span> Docker Sandbox: ${dockerOk ? "Ready" : "Unavailable"}</span>
    <span class="health-item tabular">Queue Depth: <strong>${h.queue_depth ?? 0}</strong></span>
  `;
}

function renderExams() {
  if (exams.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No exams yet. Click "Create Exam" to add one.</td></tr>`;
    return;
  }

  tbody.innerHTML = exams
    .map((exam) => {
      const pubBadge = exam.is_published
        ? `<span class="badge badge-success">Published</span>`
        : `<span class="badge badge-neutral">Draft</span>`;
      const pts = (exam.problems || []).reduce((sum, p) => sum + Number(p.points || 0), 0);
      return `
        <tr>
          <td>
            <div style="font-weight:600;">${escapeHtml(exam.title)}</div>
            <div style="font-size:0.75rem;color:var(--text-muted);">${exam.problems.length} problem(s) · ${pts} pts</div>
          </td>
          <td style="font-size:0.8rem;color:var(--text-secondary);">
            ${escapeHtml(formatDateTime(exam.window_start))} – ${escapeHtml(formatDateTime(exam.window_end))}
          </td>
          <td class="tabular">${exam.duration_minutes} mins</td>
          <td>${pubBadge}</td>
          <td class="tabular" style="font-size:0.8rem;">
            ${exam.active_sessions_count || 0} active · ${exam.submitted_sessions_count || 0} done
          </td>
          <td>
            <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
              <a class="btn btn-sm btn-primary" href="/admin/exams/${encodeURIComponent(exam.id)}/monitor">Monitor</a>
              <button type="button" class="btn btn-sm" data-action="edit" data-id="${escapeHtml(exam.id)}">Edit</button>
              <button type="button" class="btn btn-sm" data-action="toggle-pub" data-id="${escapeHtml(exam.id)}">
                ${exam.is_published ? "Unpublish" : "Publish"}
              </button>
              <button type="button" class="btn btn-sm btn-danger" data-action="delete" data-id="${escapeHtml(exam.id)}">Delete</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll("button[data-action]").forEach((btn) => {
    const id = btn.dataset.id;
    const action = btn.dataset.action;
    btn.addEventListener("click", async () => {
      const exam = exams.find((e) => e.id === id);
      if (!exam) return;
      if (action === "edit") {
        openExamModal(exam);
      } else if (action === "toggle-pub") {
        try {
          await api.adminUpdateExam(id, { ...exam, is_published: !exam.is_published });
          showToast(exam.is_published ? "Exam unpublished." : "Exam published.", "success");
          await refreshData();
        } catch (err) {
          showToast(err.message || "Update failed.", "error");
        }
      } else if (action === "delete") {
        if (!window.confirm(`Delete "${exam.title}"?`)) return;
        try {
          await api.adminDeleteExam(id);
          showToast("Exam deleted.", "success");
          await refreshData();
        } catch (err) {
          showToast(err.message || "Could not delete exam.", "error");
        }
      }
    });
  });
}

function openExamModal(existing = null) {
  const now = new Date();
  const inTwoDays = new Date(now.getTime() + 48 * 3600 * 1000);
  const selectedMap = new Map(
    (existing?.problems || []).map((p) => [p.problem_id, Number(p.points || 50)])
  );
  const weights = existing?.violation_weights || {
    tab_switch: 3,
    window_blur: 2,
    fullscreen_exit: 2,
    paste_attempt: 3,
    copy_attempt: 2,
    context_menu: 1,
    devtools_shortcut: 3,
    heartbeat_gap: 2,
  };

  const form = document.createElement("form");
  const pickerRows = allProblems
    .map((p) => {
      const checked = selectedMap.has(p.id) ? "checked" : "";
      const pts = selectedMap.get(p.id) ?? 50;
      const totalCases = (p.sample_count || 0) + (p.hidden_count || 0);
      return `
        <div class="picker-row">
          <label class="checkbox-row" style="flex:1;">
            <input type="checkbox" class="prob-check" value="${escapeHtml(p.id)}" ${checked} />
            <span>${escapeHtml(p.title)} <span style="color:var(--text-muted);font-size:0.75rem;">(${totalCases} tests)</span></span>
          </label>
          <input type="number" class="form-input prob-pts" data-pid="${escapeHtml(p.id)}" value="${pts}" min="1" max="1000" style="width:84px;padding:0.3rem 0.5rem;" />
        </div>
      `;
    })
    .join("");

  form.innerHTML = `
    <div id="modal-error" class="form-error hidden"></div>
    <div class="form-group">
      <label class="form-label">Exam Title</label>
      <input class="form-input" name="title" required value="${escapeHtml(existing?.title || "")}" placeholder="Mid-Term Coding Assessment" />
    </div>
    <div class="form-group">
      <label class="form-label">Description</label>
      <textarea class="form-textarea" name="description" style="min-height:64px;">${escapeHtml(existing?.description || "")}</textarea>
    </div>
    <div class="form-row">
      <div class="form-group">
        <label class="form-label">Window Start</label>
        <input class="form-input" type="datetime-local" name="window_start" required value="${toLocalDateTimeInput(existing?.window_start || now.toISOString())}" />
      </div>
      <div class="form-group">
        <label class="form-label">Window End</label>
        <input class="form-input" type="datetime-local" name="window_end" required value="${toLocalDateTimeInput(existing?.window_end || inTwoDays.toISOString())}" />
      </div>
    </div>
    <div class="form-row">
      <div class="form-group">
        <label class="form-label">Duration (minutes)</label>
        <input class="form-input" type="number" name="duration_minutes" min="5" max="360" required value="${existing?.duration_minutes ?? 60}" />
      </div>
      <div class="form-group">
        <label class="form-label">Max Violation Score (auto-lock)</label>
        <input class="form-input" type="number" name="max_violation_score" min="1" max="100" required value="${existing?.max_violation_score ?? 10}" />
      </div>
    </div>
    <div style="display:flex;gap:1.25rem;flex-wrap:wrap;margin-bottom:1rem;">
      <label class="checkbox-row">
        <input type="checkbox" name="is_published" ${existing?.is_published ? "checked" : ""} />
        <span>Published (visible to students)</span>
      </label>
      <label class="checkbox-row">
        <input type="checkbox" name="show_results_after_submit" ${existing ? (existing.show_results_after_submit ? "checked" : "") : "checked"} />
        <span>Show score after submit</span>
      </label>
    </div>
    <div class="form-group">
      <label class="form-label">Assign Problems &amp; Point Weights</label>
      <div class="picker-list">
        ${pickerRows || `<div style="color:var(--text-muted);font-size:0.8rem;padding:0.5rem;">Create problems first in the Problems page.</div>`}
      </div>
    </div>
    <div class="section-divider">
      <div class="form-label" style="margin-bottom:0.6rem;">Violation Penalty Weights</div>
      <div class="weights-grid">
        ${Object.entries(weights)
          .map(
            ([k, v]) => `
            <div class="form-group" style="margin-bottom:0;">
              <label class="form-label">${escapeHtml(k)}</label>
              <input class="form-input" type="number" min="0" max="100" name="w_${escapeHtml(k)}" value="${v}" />
            </div>
          `
          )
          .join("")}
      </div>
    </div>
  `;

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn-primary";
  saveBtn.textContent = existing ? "Save Changes" : "Create Exam";

  const modal = openModal({
    title: existing ? "Edit Exam" : "Create Exam",
    bodyNode: form,
    footerNode: saveBtn,
    wide: true,
  });

  saveBtn.addEventListener("click", async () => {
    const errEl = form.querySelector("#modal-error");
    errEl.classList.add("hidden");

    const problems = [];
    form.querySelectorAll(".prob-check:checked").forEach((cb, idx) => {
      const pid = cb.value;
      const ptsInput = form.querySelector(`.prob-pts[data-pid="${CSS.escape(pid)}"]`);
      problems.push({
        problem_id: pid,
        points: Number(ptsInput?.value || 50),
        order_index: idx,
      });
    });

    if (problems.length === 0) {
      errEl.textContent = "Select at least one problem.";
      errEl.classList.remove("hidden");
      return;
    }

    const fd = new FormData(form);
    const payload = {
      title: String(fd.get("title") || "").trim(),
      description: String(fd.get("description") || ""),
      window_start: localDateTimeInputToIso(String(fd.get("window_start") || "")),
      window_end: localDateTimeInputToIso(String(fd.get("window_end") || "")),
      duration_minutes: Number(fd.get("duration_minutes") || 60),
      max_violation_score: Number(fd.get("max_violation_score") || 10),
      is_published: form.elements.is_published.checked,
      show_results_after_submit: form.elements.show_results_after_submit.checked,
      violation_weights: {
        tab_switch: Number(fd.get("w_tab_switch") ?? 3),
        window_blur: Number(fd.get("w_window_blur") ?? 2),
        fullscreen_exit: Number(fd.get("w_fullscreen_exit") ?? 2),
        paste_attempt: Number(fd.get("w_paste_attempt") ?? 3),
        copy_attempt: Number(fd.get("w_copy_attempt") ?? 2),
        context_menu: Number(fd.get("w_context_menu") ?? 1),
        devtools_shortcut: Number(fd.get("w_devtools_shortcut") ?? 3),
        heartbeat_gap: Number(fd.get("w_heartbeat_gap") ?? 2),
      },
      problems,
    };

    saveBtn.disabled = true;
    try {
      if (existing) {
        await api.adminUpdateExam(existing.id, payload);
        showToast("Exam updated.", "success");
      } else {
        await api.adminCreateExam(payload);
        showToast("Exam created.", "success");
      }
      modal.close();
      await refreshData();
    } catch (err) {
      errEl.textContent = err.message || "Failed to save exam.";
      errEl.classList.remove("hidden");
    } finally {
      saveBtn.disabled = false;
    }
  });
}

newExamBtn.addEventListener("click", () => openExamModal(null));

async function refreshData() {
  const [health, examRes, probRes] = await Promise.all([
    api.health(),
    api.adminListExams(),
    api.adminListProblems(),
  ]);
  renderHealth(health);
  exams = examRes.exams || [];
  allProblems = probRes.problems || [];
  renderExams();
}

async function init() {
  try {
    const user = await api.me();
    if (user.role !== "admin") {
      window.location.href = "/dashboard";
      return;
    }
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: "admin", active: "exams" });
    await refreshData();
  } catch (err) {
    showToast(err.message || "Failed to load admin console.", "error");
  }
}

init();
