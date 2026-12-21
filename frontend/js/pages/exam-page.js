import { AntiCheatMonitor } from "../components/anti-cheat.js";
import { CodeEditor } from "../components/code-editor.js";
import { ConsolePanel } from "../components/console-panel.js";
import { ExamTimer } from "../components/exam-timer.js";
import { api } from "../core/api.js";
import { detectDevice, supportsFullscreen } from "../core/device.js";
import { getToken } from "../core/store.js";
import {
  escapeHtml,
  extractExamIdFromPath,
  formatDateTime,
  getVerdictBadgeClass,
  openModal,
  showToast,
} from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const examId = extractExamIdFromPath();
const deviceType = detectDevice();
const canFullscreen = supportsFullscreen();

const shell = document.getElementById("exam-shell");
const titleEl = document.getElementById("exam-title");
const pillsEl = document.getElementById("problem-pills");
const violationPill = document.getElementById("violation-pill");
const timerPill = document.getElementById("timer-pill");
const finishBtn = document.getElementById("finish-btn");
const problemPane = document.getElementById("problem-pane");
const langSelect = document.getElementById("language-select");
const resetBtn = document.getElementById("reset-code-btn");
const saveStatusEl = document.getElementById("save-status");
const editorMount = document.getElementById("editor-mount");
const runBtn = document.getElementById("run-btn");
const submitBtn = document.getElementById("submit-btn");
const consoleBody = document.getElementById("console-body");
const mobileTabs = document.querySelectorAll(".mobile-tab");

const state = {
  session: null,
  exam: null,
  problems: [],
  submissions: [],
  activeProblemId: null,
  activeLanguage: "python",
  codeCache: new Map(), // key: `${problemId}:${lang}` -> code
  pendingSubmissionId: null,
  isPolling: false,
  saveTimer: null,
  heartbeatTimer: null,
  violationModalOpen: false,
  fullscreenModalOpen: false,
};

let editor = null;
let timer = null;
let consolePanel = new ConsolePanel(consoleBody);
let antiCheat = null;

function draftKey(problemId, lang) {
  return `draft:${examId}:${problemId}:${lang}`;
}

function getActiveProblem() {
  return state.problems.find((p) => p.id === state.activeProblemId) || null;
}

function setMobileTab(tab) {
  shell.dataset.mobileTab = tab;
  mobileTabs.forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tab));
}

mobileTabs.forEach((btn) => {
  btn.addEventListener("click", () => setMobileTab(btn.dataset.tab));
});

function updateViolationPill(score, maxScore) {
  violationPill.textContent = `Violations ${score}/${maxScore}`;
  violationPill.classList.toggle("high", score >= Math.max(1, maxScore * 0.6));
}

function renderProblemPills() {
  pillsEl.innerHTML = state.problems
    .map((p, idx) => {
      const active = p.id === state.activeProblemId ? "active" : "";
      const solved = p.earned_points >= p.points && p.points > 0 ? "solved" : "";
      const check = solved ? "✓" : "";
      return `<button type="button" class="problem-pill ${active} ${solved}" data-pid="${escapeHtml(p.id)}">P${idx + 1}${check}</button>`;
    })
    .join("");

  pillsEl.querySelectorAll(".problem-pill").forEach((btn) => {
    btn.addEventListener("click", () => switchProblem(btn.dataset.pid));
  });
}

function renderProblemPane() {
  const problem = getActiveProblem();
  if (!problem) return;

  const samplesHtml = (problem.sample_test_cases || [])
    .map(
      (tc, i) => `
      <div class="sample-card">
        <div style="font-size:0.75rem;font-weight:600;color:var(--text-secondary);margin-bottom:0.4rem;">Sample ${i + 1}</div>
        <div class="io-block"><div class="io-label">Input</div><pre class="io-pre">${escapeHtml(tc.input_data)}</pre></div>
        <div class="io-block"><div class="io-label">Output</div><pre class="io-pre">${escapeHtml(tc.expected_output)}</pre></div>
      </div>
    `
    )
    .join("");

  const problemSubs = state.submissions.filter((s) => s.problem_id === problem.id);
  const subsHtml =
    problemSubs.length === 0
      ? `<div style="color:var(--text-muted);font-size:0.8rem;">No graded submissions yet.</div>`
      : `
        <div class="mini-table-wrap">
          <table class="mini-table">
            <thead>
              <tr><th>Verdict</th><th>Passed</th><th>Score</th><th>Time</th></tr>
            </thead>
            <tbody>
              ${problemSubs
                .slice(0, 8)
                .map(
                  (s) => `
                  <tr>
                    <td><span class="badge ${getVerdictBadgeClass(s.verdict)}">${escapeHtml(s.verdict)}</span></td>
                    <td class="tabular">${s.passed_tests}/${s.total_tests}</td>
                    <td class="tabular">${s.earned_points}</td>
                    <td>${escapeHtml(formatDateTime(s.created_at))}</td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;

  problemPane.innerHTML = `
    <div class="problem-head">
      <h1 class="problem-title">${escapeHtml(problem.title)}</h1>
      <div class="problem-badges">
        <span class="badge badge-neutral">${escapeHtml(problem.difficulty)}</span>
        <span class="badge badge-info tabular">${problem.earned_points} / ${problem.points} pts</span>
      </div>
    </div>
    <div class="problem-badges" style="margin-bottom:0.75rem;">
      <span class="badge badge-neutral tabular">Time: ${problem.time_limit_ms} ms</span>
      <span class="badge badge-neutral tabular">Mem: ${problem.memory_limit_mb} MB</span>
    </div>
    <p class="problem-prose">${escapeHtml(problem.description_md)}</p>
    ${problem.input_format ? `<div class="problem-section"><h3>Input Format</h3><p class="problem-prose">${escapeHtml(problem.input_format)}</p></div>` : ""}
    ${problem.output_format ? `<div class="problem-section"><h3>Output Format</h3><p class="problem-prose">${escapeHtml(problem.output_format)}</p></div>` : ""}
    ${problem.constraints_text ? `<div class="problem-section"><h3>Constraints</h3><p class="problem-prose mono" style="font-size:0.82rem;">${escapeHtml(problem.constraints_text)}</p></div>` : ""}
    ${samplesHtml ? `<div class="problem-section"><h3>Sample Test Cases</h3>${samplesHtml}</div>` : ""}
    <div class="problem-section"><h3>My Submissions</h3>${subsHtml}</div>
  `;
}

function loadBestDraft(problem, lang) {
  const cacheKey = `${problem.id}:${lang}`;
  if (state.codeCache.has(cacheKey)) {
    return state.codeCache.get(cacheKey);
  }

  let localEntry = null;
  try {
    const raw = localStorage.getItem(draftKey(problem.id, lang));
    if (raw) localEntry = JSON.parse(raw);
  } catch {
    localEntry = null;
  }

  const serverDraft = state.session?.drafts?.[problem.id];
  const serverMatches = serverDraft && serverDraft.language === lang ? serverDraft : null;

  let chosen = problem.starter_code?.[lang] || "";
  if (localEntry && serverMatches) {
    chosen =
      new Date(localEntry.updated_at).getTime() >= new Date(serverMatches.updated_at).getTime()
        ? localEntry.code
        : serverMatches.code;
  } else if (localEntry) {
    chosen = localEntry.code;
  } else if (serverMatches) {
    chosen = serverMatches.code;
  }

  state.codeCache.set(cacheKey, chosen);
  return chosen;
}

function populateLanguageSelect(problem) {
  const allowed = problem.allowed_languages || ["python", "javascript"];
  langSelect.innerHTML = allowed
    .map((lang) => {
      const label = lang === "javascript" ? "JavaScript (Node)" : "Python 3";
      return `<option value="${lang}">${label}</option>`;
    })
    .join("");
  if (!allowed.includes(state.activeLanguage)) {
    state.activeLanguage = allowed[0];
  }
  langSelect.value = state.activeLanguage;
}

function switchProblem(problemId) {
  if (problemId === state.activeProblemId) return;
  state.activeProblemId = problemId;
  const problem = getActiveProblem();
  if (!problem) return;

  populateLanguageSelect(problem);
  const code = loadBestDraft(problem, state.activeLanguage);
  editor?.setLanguage(state.activeLanguage);
  editor?.setValue(code);
  renderProblemPills();
  renderProblemPane();
  consolePanel.renderIdle();
}

function persistLocalDraft(problemId, lang, code) {
  const cacheKey = `${problemId}:${lang}`;
  state.codeCache.set(cacheKey, code);
  try {
    localStorage.setItem(
      draftKey(problemId, lang),
      JSON.stringify({ code, updated_at: new Date().toISOString() })
    );
  } catch {
    // Ignore storage quota errors
  }
}

function scheduleServerDraftSave() {
  saveStatusEl.textContent = "Unsaved...";
  if (state.saveTimer) window.clearTimeout(state.saveTimer);
  const pid = state.activeProblemId;
  const lang = state.activeLanguage;
  state.saveTimer = window.setTimeout(async () => {
    const code = editor ? editor.getValue() : "";
    try {
      await api.saveDraft(examId, pid, { language: lang, code });
      saveStatusEl.textContent = "Saved";
    } catch {
      saveStatusEl.textContent = "Saved locally";
    }
  }, 5000);
}

langSelect.addEventListener("change", () => {
  const problem = getActiveProblem();
  if (!problem) return;
  state.activeLanguage = langSelect.value;
  const code = loadBestDraft(problem, state.activeLanguage);
  editor?.setLanguage(state.activeLanguage);
  editor?.setValue(code);
});

resetBtn.addEventListener("click", () => {
  const problem = getActiveProblem();
  if (!problem) return;
  const starter = problem.starter_code?.[state.activeLanguage] || "";
  editor?.setValue(starter);
  persistLocalDraft(problem.id, state.activeLanguage, starter);
  scheduleServerDraftSave();
  showToast("Reset to starter code.", "info");
});

function setRunningButtons(busy) {
  runBtn.disabled = busy;
  submitBtn.disabled = busy;
}

async function pollSubmission(submissionId, mode) {
  state.isPolling = true;
  state.pendingSubmissionId = submissionId;
  try {
    while (state.isPolling) {
      const sub = await api.getSubmission(submissionId);
      const problem = state.problems.find((p) => p.id === sub.problem_id);
      const sampleMap = new Map((problem?.sample_test_cases || []).map((tc) => [tc.id, tc]));

      if (sub.verdict === "QUEUED" || sub.verdict === "RUNNING") {
        consolePanel.renderPending(sub.verdict, mode);
        await new Promise((resolve) => window.setTimeout(resolve, 1000));
        continue;
      }

      consolePanel.renderSubmission(sub, sampleMap);
      if (mode === "submit") {
        const refreshed = await api.listExamSubmissions(examId);
        state.submissions = refreshed.submissions || [];
        if (problem && sub.earned_points > problem.earned_points) {
          problem.earned_points = sub.earned_points;
        }
        renderProblemPills();
        renderProblemPane();
      }
      break;
    }
  } catch (err) {
    consolePanel.renderError(err.message || "Failed to fetch submission verdict.");
  } finally {
    state.isPolling = false;
    state.pendingSubmissionId = null;
    setRunningButtons(false);
  }
}

async function execute(mode) {
  const problem = getActiveProblem();
  if (!problem || state.isPolling) return;

  const source_code = editor ? editor.getValue() : "";
  persistLocalDraft(problem.id, state.activeLanguage, source_code);
  setRunningButtons(true);
  consolePanel.renderPending("QUEUED", mode);
  if (window.innerWidth <= 900) {
    setMobileTab("output");
  }

  try {
    const payload = {
      exam_id: examId,
      problem_id: problem.id,
      language: state.activeLanguage,
      source_code,
    };
    const res = mode === "submit" ? await api.submitCode(payload) : await api.runCode(payload);
    await pollSubmission(res.submission_id, mode);
  } catch (err) {
    consolePanel.renderError(err.message || "Submission rejected.");
    setRunningButtons(false);
  }
}

runBtn.addEventListener("click", () => execute("run"));
submitBtn.addEventListener("click", () => execute("submit"));

function cleanupTimersAndProctoring() {
  antiCheat?.stop();
  timer?.stop();
  if (state.heartbeatTimer) window.clearInterval(state.heartbeatTimer);
  if (state.saveTimer) window.clearTimeout(state.saveTimer);
}

function redirectToSummary() {
  cleanupTimersAndProctoring();
  window.location.href = `/exam/${encodeURIComponent(examId)}/summary`;
}

function showClosedOverlay(status) {
  cleanupTimersAndProctoring();
  const title = status === "locked_violation" ? "Exam Locked" : "Time Expired";
  const body =
    status === "locked_violation"
      ? "Your exam was locked because the violation limit was exceeded."
      : "Your exam time has expired and your best submissions are saved.";
  const footer = document.createElement("button");
  footer.type = "button";
  footer.className = "btn btn-primary";
  footer.textContent = "View Summary";
  footer.addEventListener("click", redirectToSummary);

  openModal({
    title,
    bodyNode: body,
    footerNode: footer,
    closable: false,
  });
}

async function handleViolation(eventType, metadata) {
  try {
    const res = await api.reportViolation({
      exam_id: examId,
      event_type: eventType,
      metadata,
    });
    updateViolationPill(res.violation_score, res.max_violation_score);

    if (res.session_status !== "in_progress") {
      showClosedOverlay(res.session_status);
      return;
    }

    if (res.recorded && !state.violationModalOpen) {
      state.violationModalOpen = true;
      const body = document.createElement("p");
      body.style.margin = "0";
      body.textContent = res.warning_message;

      const ackBtn = document.createElement("button");
      ackBtn.type = "button";
      ackBtn.className = "btn btn-primary";
      ackBtn.textContent = "I Understand";

      const modal = openModal({
        title: "Exam Rule Warning",
        bodyNode: body,
        footerNode: ackBtn,
        closable: false,
        onClose: () => {
          state.violationModalOpen = false;
        },
      });
      ackBtn.addEventListener("click", () => modal.close());
    }
  } catch {
    // Do not interrupt student if transient network error occurs on report
  }
}

function promptReturnFullscreen() {
  if (!canFullscreen || state.fullscreenModalOpen || state.violationModalOpen) return;
  state.fullscreenModalOpen = true;
  const body = document.createElement("p");
  body.style.margin = "0";
  body.textContent = "Please return to fullscreen mode to continue your exam.";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "btn btn-primary";
  btn.textContent = "Re-enter Fullscreen";

  const modal = openModal({
    title: "Fullscreen Required",
    bodyNode: body,
    footerNode: btn,
    closable: false,
    onClose: () => {
      state.fullscreenModalOpen = false;
    },
  });
  btn.addEventListener("click", async () => {
    try {
      await document.documentElement.requestFullscreen();
    } catch {
      // Allow closing modal if browser blocks it
    }
    modal.close();
  });
}

finishBtn.addEventListener("click", () => {
  const body = document.createElement("p");
  body.style.margin = "0";
  body.textContent = "Are you sure you want to finish and submit this exam? You cannot reopen it afterward.";

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "0.5rem";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn";
  cancelBtn.textContent = "Keep Working";

  const confirmBtn = document.createElement("button");
  confirmBtn.type = "button";
  confirmBtn.className = "btn btn-danger";
  confirmBtn.textContent = "Finish Exam";

  footer.append(cancelBtn, confirmBtn);
  const modal = openModal({ title: "Finish Exam", bodyNode: body, footerNode: footer });

  cancelBtn.addEventListener("click", () => modal.close());
  confirmBtn.addEventListener("click", async () => {
    confirmBtn.disabled = true;
    confirmBtn.textContent = "Submitting...";
    try {
      await api.finishExam(examId);
      modal.close();
      redirectToSummary();
    } catch (err) {
      showToast(err.message || "Could not finish exam.", "error");
      confirmBtn.disabled = false;
      confirmBtn.textContent = "Finish Exam";
    }
  });
});

function startHeartbeat(intervalSec) {
  const ms = Math.max(10, Number(intervalSec) || 15) * 1000;
  state.heartbeatTimer = window.setInterval(async () => {
    try {
      const hb = await api.heartbeat(examId);
      timer?.sync(hb.remaining_seconds);
      updateViolationPill(hb.violation_score, hb.max_violation_score);
      if (hb.status !== "in_progress") {
        showClosedOverlay(hb.status);
      }
    } catch {
      // Transient drop handled gracefully; next tick retries
    }
  }, ms);
}

async function init() {
  try {
    const [sessionData, subsData] = await Promise.all([
      api.getExamSession(examId),
      api.listExamSubmissions(examId),
    ]);

    state.session = sessionData.session;
    state.exam = sessionData.exam;
    state.problems = sessionData.problems || [];
    state.submissions = subsData.submissions || [];

    if (state.session.status !== "in_progress") {
      redirectToSummary();
      return;
    }

    titleEl.textContent = state.exam.title;
    updateViolationPill(state.session.violation_score, state.exam.max_violation_score);

    timer = new ExamTimer(timerPill, {
      initialSeconds: sessionData.remaining_seconds,
      onExpire: () => showClosedOverlay("expired"),
    });
    timer.start();

    if (state.problems.length > 0) {
      state.activeProblemId = state.problems[0].id;
      const firstProblem = state.problems[0];
      const serverDraft = state.session.drafts?.[firstProblem.id];
      if (serverDraft && firstProblem.allowed_languages.includes(serverDraft.language)) {
        state.activeLanguage = serverDraft.language;
      } else {
        state.activeLanguage = firstProblem.allowed_languages[0] || "python";
      }
      populateLanguageSelect(firstProblem);
      renderProblemPills();
      renderProblemPane();

      const initialCode = loadBestDraft(firstProblem, state.activeLanguage);
      editor = new CodeEditor(editorMount, {
        initialCode,
        language: state.activeLanguage,
        onChange: (code) => {
          persistLocalDraft(state.activeProblemId, state.activeLanguage, code);
          scheduleServerDraftSave();
        },
        onClipboardViolation: (type, meta) => antiCheat?.report(type, meta),
      });
      await editor.init();
    }

    antiCheat = new AntiCheatMonitor({
      deviceType,
      onViolation: handleViolation,
      onFullscreenExit: promptReturnFullscreen,
    });
    antiCheat.start();
    startHeartbeat(state.exam.heartbeat_interval_seconds || 15);
  } catch (err) {
    if (err.status === 404) {
      window.location.href = `/exam/${encodeURIComponent(examId)}/instructions`;
      return;
    }
    showToast(err.message || "Failed to load exam workspace.", "error");
    problemPane.innerHTML = `<div class="empty-state">${escapeHtml(err.message || "Unable to load exam.")}</div>`;
  }
}

init();
