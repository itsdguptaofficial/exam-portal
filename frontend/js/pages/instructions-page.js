import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { detectDevice, supportsFullscreen } from "../core/device.js";
import { getToken, setAuth } from "../core/store.js";
import { escapeHtml, extractExamIdFromPath, formatDateTime } from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const examId = extractExamIdFromPath();
const deviceType = detectDevice();
const canFullscreen = supportsFullscreen();

const navbarRoot = document.getElementById("navbar-root");
const titleEl = document.getElementById("exam-title");
const descEl = document.getElementById("exam-desc");
const metaGrid = document.getElementById("meta-grid");
const deviceBadge = document.getElementById("device-badge");
const rulesList = document.getElementById("rules-list");
const agreeCheckbox = document.getElementById("agree-checkbox");
const startBtn = document.getElementById("start-btn");
const errorBox = document.getElementById("error-box");

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

function renderRules(maxViolations) {
  deviceBadge.textContent = deviceType === "android" ? "Android Touch Mode" : "Desktop Mode";
  const rules = [
    "Your timer is controlled by the server and continues even if you close the browser.",
    "Code is automatically saved locally and synced to the server every few seconds.",
    "Copy, paste, cut, and right-click context menus are disabled during the exam.",
    `Switching tabs or apps is logged. Reaching ${maxViolations} violation points auto-locks the exam.`,
  ];

  if (deviceType === "desktop") {
    rules.push("Fullscreen mode is required on desktop. Exiting fullscreen or losing window focus logs a violation.");
    rules.push("Developer tools shortcuts (F12, Ctrl/Cmd+Shift+I/J, Ctrl/Cmd+U) are blocked.");
  } else {
    rules.push("Forced fullscreen and window-blur penalties are disabled on Android so your keyboard/notifications do not cause false positives.");
  }

  rulesList.innerHTML = rules.map((r) => `<li>${escapeHtml(r)}</li>`).join("");
  startBtn.textContent = canFullscreen ? "Enter Fullscreen & Start Exam" : "Start Exam";
}

agreeCheckbox.addEventListener("change", () => {
  startBtn.disabled = !agreeCheckbox.checked;
});

startBtn.addEventListener("click", async () => {
  if (!examId) return;
  errorBox.classList.add("hidden");
  startBtn.disabled = true;
  startBtn.textContent = "Starting...";

  try {
    await api.startExam(examId, deviceType);
    if (canFullscreen) {
      try {
        await document.documentElement.requestFullscreen();
      } catch {
        // Proceed even if browser declines fullscreen request
      }
    }
    window.location.href = `/exam/${encodeURIComponent(examId)}`;
  } catch (err) {
    showError(err.message || "Could not start exam.");
    startBtn.disabled = !agreeCheckbox.checked;
    startBtn.textContent = canFullscreen ? "Enter Fullscreen & Start Exam" : "Start Exam";
  }
});

async function init() {
  try {
    const user = await api.me();
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: "student", active: "dashboard" });

    const data = await api.listExams();
    const exam = (data.exams || []).find((e) => e.id === examId);
    if (!exam) {
      showError("Exam not found or not published.");
      titleEl.textContent = "Exam Unavailable";
      return;
    }

    if (exam.my_session_status === "in_progress") {
      window.location.href = `/exam/${encodeURIComponent(examId)}`;
      return;
    }
    if (["submitted", "locked_violation", "expired"].includes(exam.my_session_status)) {
      window.location.href = `/exam/${encodeURIComponent(examId)}/summary`;
      return;
    }

    titleEl.textContent = exam.title;
    descEl.textContent = exam.description || "";
    metaGrid.innerHTML = `
      <div class="info-kv"><span>Duration</span><strong class="tabular">${exam.duration_minutes} mins</strong></div>
      <div class="info-kv"><span>Problems</span><strong class="tabular">${exam.problem_count}</strong></div>
      <div class="info-kv"><span>Total Points</span><strong class="tabular">${exam.total_points}</strong></div>
      <div class="info-kv"><span>Window Closes</span><strong style="font-size:0.95rem;">${escapeHtml(formatDateTime(exam.window_end))}</strong></div>
    `;
    renderRules(exam.max_violation_score || 10);
  } catch (err) {
    showError(err.message || "Failed to load exam details.");
  }
}

init();
