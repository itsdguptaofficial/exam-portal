import { escapeHtml, getVerdictBadgeClass } from "../core/ui.js";

export class ConsolePanel {
  constructor(container) {
    this.container = container;
    this.activeCaseIdx = 0;
    this.lastSubmission = null;
    this.renderIdle();
  }

  renderIdle() {
    this.container.innerHTML = `<div class="console-empty">Run your code against sample tests or submit to grade all test cases.</div>`;
  }

  renderPending(verdict, mode) {
    const label = verdict === "RUNNING" ? "Running in sandbox..." : "Queued for execution...";
    this.container.innerHTML = `
      <div class="console-summary">
        <span class="badge badge-info">${escapeHtml(verdict)}</span>
        <span class="console-meta">${mode === "submit" ? "Grading all test cases" : "Running sample tests"} — ${escapeHtml(label)}</span>
      </div>
    `;
  }

  renderError(message) {
    this.container.innerHTML = `
      <div class="console-summary">
        <span class="badge badge-danger">Error</span>
        <span class="console-meta">${escapeHtml(message)}</span>
      </div>
    `;
  }

  renderSubmission(submission, sampleMap = new Map()) {
    this.lastSubmission = submission;
    const results = submission.test_results || [];
    if (this.activeCaseIdx >= results.length) {
      this.activeCaseIdx = 0;
    }

    const badgeCls = getVerdictBadgeClass(submission.verdict);
    const scoreText =
      submission.mode === "submit"
        ? ` · ${submission.earned_points} pts`
        : "";

    const summaryHtml = `
      <div class="console-summary">
        <span class="badge ${badgeCls}">${escapeHtml(submission.verdict)}</span>
        <span class="console-meta tabular">
          ${submission.passed_tests} / ${submission.total_tests} passed · ${submission.runtime_ms} ms${escapeHtml(scoreText)}
        </span>
      </div>
    `;

    const globalErrHtml = submission.error_message
      ? `<div class="console-error-box">${escapeHtml(submission.error_message)}</div>`
      : "";

    if (results.length === 0) {
      this.container.innerHTML = summaryHtml + globalErrHtml;
      return;
    }

    const tabsHtml = results
      .map((item, idx) => {
        const cls = getVerdictBadgeClass(item.status);
        const name = item.is_sample ? `Case ${idx + 1}` : `Hidden ${idx + 1}`;
        const active = idx === this.activeCaseIdx ? "active" : "";
        return `
          <button type="button" class="case-tab ${active}" data-idx="${idx}">
            <span>${escapeHtml(name)}</span>
            <span class="badge ${cls}">${escapeHtml(item.status)}</span>
          </button>
        `;
      })
      .join("");

    const current = results[this.activeCaseIdx];
    const sampleDef = sampleMap.get(current.test_case_id);
    let detailHtml = "";

    if (!current.is_sample) {
      detailHtml = `
        <div class="case-detail">
          <div class="case-hidden-note">
            Hidden test case — status: <strong>${escapeHtml(current.status)}</strong> (${current.runtime_ms} ms).
          </div>
          ${
            current.stderr_preview
              ? `<div class="io-block"><div class="io-label">Error Output</div><pre class="io-pre">${escapeHtml(current.stderr_preview)}</pre></div>`
              : ""
          }
        </div>
      `;
    } else {
      detailHtml = `
        <div class="case-detail">
          ${
            sampleDef
              ? `<div class="io-block"><div class="io-label">Input</div><pre class="io-pre">${escapeHtml(sampleDef.input_data)}</pre></div>`
              : ""
          }
          ${
            current.expected_preview !== null && current.expected_preview !== undefined
              ? `<div class="io-block"><div class="io-label">Expected Output</div><pre class="io-pre">${escapeHtml(current.expected_preview)}</pre></div>`
              : ""
          }
          <div class="io-block"><div class="io-label">Your Output</div><pre class="io-pre">${escapeHtml(current.stdout_preview ?? "")}</pre></div>
          ${
            current.stderr_preview
              ? `<div class="io-block"><div class="io-label">Stderr</div><pre class="io-pre io-pre-err">${escapeHtml(current.stderr_preview)}</pre></div>`
              : ""
          }
        </div>
      `;
    }

    this.container.innerHTML = summaryHtml + globalErrHtml + `<div class="case-tabs">${tabsHtml}</div>` + detailHtml;
    this.container.querySelectorAll(".case-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeCaseIdx = Number(btn.dataset.idx);
        this.renderSubmission(this.lastSubmission, sampleMap);
      });
    });
  }
}
