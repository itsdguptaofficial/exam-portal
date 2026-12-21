import { api } from "../core/api.js";
import { clearAuth, getUser } from "../core/store.js";
import { escapeHtml } from "../core/ui.js";

export function renderNavbar(container, { mode = "student", active = "" } = {}) {
  if (!container) return;
  const user = getUser();
  const displayName = user ? user.full_name || user.username : "";
  const homeHref = mode === "admin" ? "/admin" : "/dashboard";

  const adminLinks =
    mode === "admin"
      ? `
        <a class="navbar-link ${active === "exams" ? "active" : ""}" href="/admin">Exams</a>
        <a class="navbar-link ${active === "problems" ? "active" : ""}" href="/admin/problems">Problems</a>
      `
      : `
        <a class="navbar-link ${active === "dashboard" ? "active" : ""}" href="/dashboard">Exams</a>
      `;

  container.innerHTML = `
    <header class="navbar">
      <a class="navbar-brand" href="${homeHref}">
        <span class="brand-mark">&lt;/&gt;</span>
        <span>ExamPortal</span>
      </a>
      <nav class="navbar-links">${adminLinks}</nav>
      <div class="navbar-right">
        <div class="user-chip">
          <span class="user-name-text">${escapeHtml(displayName)}</span>
          ${user ? `<span class="badge badge-neutral">${escapeHtml(user.role)}</span>` : ""}
        </div>
        <button type="button" class="btn btn-sm" id="navbar-logout-btn">Log out</button>
      </div>
    </header>
  `;

  const logoutBtn = container.querySelector("#navbar-logout-btn");
  logoutBtn?.addEventListener("click", async () => {
    try {
      await api.logout();
    } catch {
      // Proceed with local logout even if token already expired
    }
    clearAuth();
    window.location.href = "/";
  });
}
