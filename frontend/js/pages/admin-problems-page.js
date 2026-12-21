import { renderNavbar } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getToken, setAuth } from "../core/store.js";
import { escapeHtml, openModal, showToast } from "../core/ui.js";

if (!getToken()) {
  window.location.href = "/";
}

const navbarRoot = document.getElementById("navbar-root");
const listEl = document.getElementById("problem-list");
const editorCard = document.getElementById("editor-card");
const newBtn = document.getElementById("new-problem-btn");

let problems = [];
let selectedProblem = null;
let testCases = [];

function renderList() {
  if (problems.length === 0) {
    listEl.innerHTML = `<div class="empty-state">No problems yet.</div>`;
    return;
  }
  listEl.innerHTML = problems
    .map((p) => {
      const active = selectedProblem?.id === p.id ? "active" : "";
      return `
        <button type="button" class="sidebar-item ${active}" data-id="${escapeHtml(p.id)}">
          <span class="sidebar-item-title">${escapeHtml(p.title)}</span>
          <span class="sidebar-item-meta">${escapeHtml(p.difficulty)} · ${p.sample_count} sample · ${p.hidden_count} hidden</span>
        </button>
      `;
    })
    .join("");

  listEl.querySelectorAll(".sidebar-item").forEach((btn) => {
    btn.addEventListener("click", () => selectProblem(btn.dataset.id));
  });
}

function renderEditor(problem = null, cases = []) {
  const isNew = !problem;
  const allowed = problem?.allowed_languages || ["python", "javascript"];

  editorCard.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:0.75rem;margin-bottom:1rem;flex-wrap:wrap;">
      <h2 style="margin:0;font-size:1.125rem;">${isNew ? "New Problem" : escapeHtml(problem.title)}</h2>
      ${!isNew ? `<button type="button" class="btn btn-danger btn-sm" id="delete-problem-btn">Delete Problem</button>` : ""}
    </div>
    <form id="problem-form">
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Title</label>
          <input class="form-input" name="title" required value="${escapeHtml(problem?.title || "")}" placeholder="Sum of Two Numbers" />
        </div>
        <div class="form-group">
          <label class="form-label">Slug (unique)</label>
          <input class="form-input mono" name="slug" required value="${escapeHtml(problem?.slug || "")}" placeholder="sum-of-two-numbers" />
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Difficulty</label>
          <select class="form-select" name="difficulty">
            <option value="easy" ${problem?.difficulty === "easy" ? "selected" : ""}>Easy</option>
            <option value="medium" ${problem?.difficulty === "medium" ? "selected" : ""}>Medium</option>
            <option value="hard" ${problem?.difficulty === "hard" ? "selected" : ""}>Hard</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Allowed Languages</label>
          <div style="display:flex;gap:1rem;padding-top:0.45rem;">
            <label class="checkbox-row"><input type="checkbox" name="lang_python" ${allowed.includes("python") ? "checked" : ""} /><span>Python 3</span></label>
            <label class="checkbox-row"><input type="checkbox" name="lang_javascript" ${allowed.includes("javascript") ? "checked" : ""} /><span>JavaScript</span></label>
          </div>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Time Limit (ms)</label>
          <input class="form-input" type="number" name="time_limit_ms" min="500" max="10000" value="${problem?.time_limit_ms ?? 2000}" />
        </div>
        <div class="form-group">
          <label class="form-label">Memory Limit (MB)</label>
          <input class="form-input" type="number" name="memory_limit_mb" min="32" max="512" value="${problem?.memory_limit_mb ?? 128}" />
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Problem Statement</label>
        <textarea class="form-textarea" name="description_md" required>${escapeHtml(problem?.description_md || "")}</textarea>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Input Format</label>
          <textarea class="form-textarea" name="input_format" style="min-height:68px;">${escapeHtml(problem?.input_format || "")}</textarea>
        </div>
        <div class="form-group">
          <label class="form-label">Output Format</label>
          <textarea class="form-textarea" name="output_format" style="min-height:68px;">${escapeHtml(problem?.output_format || "")}</textarea>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Constraints</label>
        <textarea class="form-textarea mono" name="constraints_text" style="min-height:56px;">${escapeHtml(problem?.constraints_text || "")}</textarea>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Python Starter Code</label>
          <textarea class="form-textarea mono" name="starter_python">${escapeHtml(problem?.starter_code?.python || "")}</textarea>
        </div>
        <div class="form-group">
          <label class="form-label">JavaScript Starter Code</label>
          <textarea class="form-textarea mono" name="starter_js">${escapeHtml(problem?.starter_code?.javascript || "")}</textarea>
        </div>
      </div>
      <div style="display:flex;justify-content:flex-end;">
        <button type="submit" class="btn btn-primary">${isNew ? "Create Problem" : "Save Problem"}</button>
      </div>
    </form>

    ${isNew ? "" : renderTestCasesSection(cases)}
  `;

  const form = editorCard.querySelector("#problem-form");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(form);
    const langs = [];
    if (form.elements.lang_python.checked) langs.push("python");
    if (form.elements.lang_javascript.checked) langs.push("javascript");
    if (langs.length === 0) {
      showToast("Select at least one allowed language.", "error");
      return;
    }

    const payload = {
      title: String(fd.get("title") || "").trim(),
      slug: String(fd.get("slug") || "").trim().toLowerCase(),
      difficulty: String(fd.get("difficulty") || "easy"),
      description_md: String(fd.get("description_md") || ""),
      input_format: String(fd.get("input_format") || ""),
      output_format: String(fd.get("output_format") || ""),
      constraints_text: String(fd.get("constraints_text") || ""),
      time_limit_ms: Number(fd.get("time_limit_ms") || 2000),
      memory_limit_mb: Number(fd.get("memory_limit_mb") || 128),
      allowed_languages: langs,
      starter_code: {
        python: String(fd.get("starter_python") || ""),
        javascript: String(fd.get("starter_js") || ""),
      },
    };

    try {
      if (isNew) {
        const created = await api.adminCreateProblem(payload);
        showToast("Problem created.", "success");
        await loadProblems();
        await selectProblem(created.id);
      } else {
        await api.adminUpdateProblem(problem.id, payload);
        showToast("Problem saved.", "success");
        await loadProblems();
        await selectProblem(problem.id);
      }
    } catch (err) {
      showToast(err.message || "Failed to save problem.", "error");
    }
  });

  if (!isNew) {
    editorCard.querySelector("#delete-problem-btn")?.addEventListener("click", async () => {
      if (!window.confirm(`Delete "${problem.title}" and all its test cases?`)) return;
      try {
        await api.adminDeleteProblem(problem.id);
        selectedProblem = null;
        testCases = [];
        showToast("Problem deleted.", "success");
        await loadProblems();
        editorCard.innerHTML = `<div class="empty-state">Select a problem or click "New Problem".</div>`;
      } catch (err) {
        showToast(err.message || "Could not delete problem.", "error");
      }
    });

    editorCard.querySelector("#add-tc-btn")?.addEventListener("click", () => openTestCaseModal(null));
    editorCard.querySelectorAll("button[data-tc-action]").forEach((btn) => {
      const tc = testCases.find((item) => item.id === btn.dataset.tcId);
      if (!tc) return;
      btn.addEventListener("click", async () => {
        if (btn.dataset.tcAction === "edit") {
          openTestCaseModal(tc);
        } else {
          if (!window.confirm("Delete this test case?")) return;
          try {
            await api.adminDeleteTestCase(selectedProblem.id, tc.id);
            showToast("Test case deleted.", "success");
            await selectProblem(selectedProblem.id);
            await loadProblems();
          } catch (err) {
            showToast(err.message || "Could not delete test case.", "error");
          }
        }
      });
    });
  }
}

function renderTestCasesSection(cases) {
  const rows = cases
    .map(
      (tc, idx) => `
      <tr>
        <td class="tabular">${idx + 1}</td>
        <td><span class="badge ${tc.is_sample ? "badge-info" : "badge-neutral"}">${tc.is_sample ? "Sample" : "Hidden"}</span></td>
        <td class="tabular">${tc.weight}</td>
        <td><code style="font-size:0.75rem;">${escapeHtml((tc.input_data || "").slice(0, 40))}</code></td>
        <td><code style="font-size:0.75rem;">${escapeHtml((tc.expected_output || "").slice(0, 40))}</code></td>
        <td>
          <div style="display:flex;gap:0.35rem;">
            <button type="button" class="btn btn-sm" data-tc-action="edit" data-tc-id="${escapeHtml(tc.id)}">Edit</button>
            <button type="button" class="btn btn-sm btn-danger" data-tc-action="delete" data-tc-id="${escapeHtml(tc.id)}">Delete</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");

  return `
    <div class="section-divider">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.75rem;">
        <h3 style="margin:0;font-size:1rem;">Test Cases (${cases.length})</h3>
        <button type="button" class="btn btn-sm btn-primary" id="add-tc-btn">Add Test Case</button>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>#</th><th>Type</th><th>Weight</th><th>Input</th><th>Expected</th><th>Actions</th></tr>
          </thead>
          <tbody>
            ${rows || `<tr><td colspan="6" class="empty-state">No test cases yet. Add at least one before assigning this problem to an exam.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function openTestCaseModal(existing = null) {
  const form = document.createElement("form");
  form.innerHTML = `
    <div class="form-group">
      <label class="form-label">Input (stdin)</label>
      <textarea class="form-textarea mono" name="input_data">${escapeHtml(existing?.input_data || "")}</textarea>
    </div>
    <div class="form-group">
      <label class="form-label">Expected Output (stdout)</label>
      <textarea class="form-textarea mono" name="expected_output">${escapeHtml(existing?.expected_output || "")}</textarea>
    </div>
    <div class="form-row">
      <div class="form-group">
        <label class="form-label">Weight</label>
        <input class="form-input" type="number" name="weight" min="1" max="100" value="${existing?.weight ?? 1}" />
      </div>
      <div class="form-group">
        <label class="form-label">Order Index</label>
        <input class="form-input" type="number" name="order_index" min="0" value="${existing?.order_index ?? testCases.length}" />
      </div>
    </div>
    <label class="checkbox-row">
      <input type="checkbox" name="is_sample" ${existing?.is_sample ? "checked" : ""} />
      <span>Sample test case (visible to students &amp; used by Run Samples)</span>
    </label>
  `;

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn-primary";
  saveBtn.textContent = existing ? "Save Test Case" : "Add Test Case";

  const modal = openModal({
    title: existing ? "Edit Test Case" : "Add Test Case",
    bodyNode: form,
    footerNode: saveBtn,
  });

  saveBtn.addEventListener("click", async () => {
    const fd = new FormData(form);
    const payload = {
      input_data: String(fd.get("input_data") ?? ""),
      expected_output: String(fd.get("expected_output") ?? ""),
      weight: Number(fd.get("weight") || 1),
      order_index: Number(fd.get("order_index") || 0),
      is_sample: form.elements.is_sample.checked,
    };

    try {
      if (existing) {
        await api.adminUpdateTestCase(selectedProblem.id, existing.id, payload);
        showToast("Test case updated.", "success");
      } else {
        await api.adminCreateTestCase(selectedProblem.id, payload);
        showToast("Test case added.", "success");
      }
      modal.close();
      await selectProblem(selectedProblem.id);
      await loadProblems();
    } catch (err) {
      showToast(err.message || "Failed to save test case.", "error");
    }
  });
}

async function selectProblem(problemId) {
  try {
    const data = await api.adminGetProblem(problemId);
    selectedProblem = data.problem;
    testCases = data.test_cases || [];
    renderList();
    renderEditor(selectedProblem, testCases);
  } catch (err) {
    showToast(err.message || "Failed to load problem.", "error");
  }
}

async function loadProblems() {
  const res = await api.adminListProblems();
  problems = res.problems || [];
  renderList();
}

newBtn.addEventListener("click", () => {
  selectedProblem = null;
  testCases = [];
  renderList();
  renderEditor(null, []);
});

async function init() {
  try {
    const user = await api.me();
    if (user.role !== "admin") {
      window.location.href = "/dashboard";
      return;
    }
    setAuth(getToken(), user);
    renderNavbar(navbarRoot, { mode: "admin", active: "problems" });
    await loadProblems();
    if (problems.length > 0) {
      await selectProblem(problems[0].id);
    }
  } catch (err) {
    showToast(err.message || "Failed to load problems.", "error");
  }
}

init();
