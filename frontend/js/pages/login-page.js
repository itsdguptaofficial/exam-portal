import { api } from "../core/api.js";
import { clearAuth, getToken, setAuth } from "../core/store.js";
import { showToast } from "../core/ui.js";

const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const errorBox = document.getElementById("auth-error");
const noticeBox = document.getElementById("auth-notice");
const tabs = document.querySelectorAll(".auth-tab");

function redirectForRole(user) {
  window.location.href = user.role === "admin" ? "/admin" : "/dashboard";
}

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

function clearError() {
  errorBox.textContent = "";
  errorBox.classList.add("hidden");
}

function setMode(mode) {
  clearError();
  tabs.forEach((tab) => {
    const active = tab.dataset.mode === mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  loginForm.classList.toggle("hidden", mode !== "login");
  registerForm.classList.toggle("hidden", mode !== "register");
}

tabs.forEach((tab) => {
  tab.addEventListener("click", () => setMode(tab.dataset.mode));
});

// Display superseded-session notice if redirected here
const savedNotice = sessionStorage.getItem("auth_notice");
if (savedNotice) {
  sessionStorage.removeItem("auth_notice");
  noticeBox.textContent = savedNotice;
  noticeBox.classList.remove("hidden");
}

// Auto-redirect if token already valid
if (getToken()) {
  api.me()
    .then((user) => redirectForRole(user))
    .catch(() => clearAuth());
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const identifier = document.getElementById("login-identifier").value.trim();
  const password = document.getElementById("login-password").value;
  if (!identifier || !password) {
    showError("Please enter both your username/email and password.");
    return;
  }

  const btn = document.getElementById("login-submit-btn");
  btn.disabled = true;
  btn.textContent = "Signing in...";
  try {
    const res = await api.login({ identifier, password });
    setAuth(res.access_token, res.user);
    redirectForRole(res.user);
  } catch (err) {
    showError(err.message || "Sign in failed.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Sign In";
  }
});

registerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const full_name = document.getElementById("reg-fullname").value.trim();
  const username = document.getElementById("reg-username").value.trim();
  const email = document.getElementById("reg-email").value.trim();
  const password = document.getElementById("reg-password").value;

  if (!full_name || !username || !email || password.length < 8) {
    showError("All fields are required and password must be at least 8 characters.");
    return;
  }

  const btn = document.getElementById("reg-submit-btn");
  btn.disabled = true;
  btn.textContent = "Creating account...";
  try {
    await api.register({ full_name, username, email, password });
    setMode("login");
    document.getElementById("login-identifier").value = username;
    document.getElementById("login-password").value = "";
    document.getElementById("login-password").focus();
    showToast("Account created! Sign in with your new credentials.", "success");
  } catch (err) {
    showError(err.message || "Registration failed.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Create Student Account";
  }
});
