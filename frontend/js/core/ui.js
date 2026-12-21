export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function ensureToastContainer() {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    container.setAttribute("aria-live", "polite");
    document.body.appendChild(container);
  }
  return container;
}

export function showToast(message, variant = "info", durationMs = 3600) {
  const container = ensureToastContainer();
  const el = document.createElement("div");
  el.className = `toast toast-${variant}`;
  el.textContent = String(message);
  container.appendChild(el);
  window.setTimeout(() => {
    el.remove();
  }, durationMs);
}

export function formatDuration(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  const mm = String(mins).padStart(2, "0");
  const ss = String(secs).padStart(2, "0");
  if (hrs > 0) {
    return `${String(hrs).padStart(2, "0")}:${mm}:${ss}`;
  }
  return `${mm}:${ss}`;
}

export function formatDateTime(isoString) {
  if (!isoString) return "—";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function toLocalDateTimeInput(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function localDateTimeInputToIso(value) {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  return d.toISOString();
}

export function getVerdictBadgeClass(verdict) {
  switch (verdict) {
    case "AC":
      return "badge-success";
    case "QUEUED":
    case "RUNNING":
      return "badge-info";
    case "TLE":
    case "MLE":
      return "badge-warning";
    case "WA":
    case "RE":
    case "SE":
      return "badge-danger";
    default:
      return "badge-neutral";
  }
}

export function getSessionStatusBadge(status) {
  switch (status) {
    case "in_progress":
      return { label: "In Progress", cls: "badge-info" };
    case "submitted":
      return { label: "Submitted", cls: "badge-success" };
    case "locked_violation":
      return { label: "Locked (Violation)", cls: "badge-danger" };
    case "expired":
      return { label: "Time Expired", cls: "badge-warning" };
    default:
      return { label: "Not Started", cls: "badge-neutral" };
  }
}

export function openModal({ title, bodyNode, footerNode = null, wide = false, closable = true, onClose = null }) {
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";

  const card = document.createElement("div");
  card.className = `modal-card${wide ? " wide" : ""}`;

  const header = document.createElement("div");
  header.className = "modal-header";

  const h = document.createElement("h2");
  h.className = "modal-title";
  h.textContent = title;
  header.appendChild(h);

  const close = () => {
    backdrop.remove();
    if (onClose) onClose();
  };

  if (closable) {
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn btn-ghost btn-sm";
    closeBtn.textContent = "Close";
    closeBtn.addEventListener("click", close);
    header.appendChild(closeBtn);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) close();
    });
  }

  card.appendChild(header);
  if (typeof bodyNode === "string") {
    const wrap = document.createElement("div");
    wrap.textContent = bodyNode;
    card.appendChild(wrap);
  } else if (bodyNode) {
    card.appendChild(bodyNode);
  }

  if (footerNode) {
    const footer = document.createElement("div");
    footer.className = "modal-footer";
    footer.appendChild(footerNode);
    card.appendChild(footer);
  }

  backdrop.appendChild(card);
  document.body.appendChild(backdrop);
  return { close, backdrop, card };
}

export function extractExamIdFromPath() {
  const match = window.location.pathname.match(/\/exam\/([^/]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function extractAdminExamIdFromPath() {
  const match = window.location.pathname.match(/\/admin\/exams\/([^/]+)\/monitor/);
  return match ? decodeURIComponent(match[1]) : null;
}
