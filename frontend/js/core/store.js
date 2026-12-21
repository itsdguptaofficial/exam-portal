const STORAGE_KEY = "coding_exam_portal_auth";

let state = loadFromSession();

function loadFromSession() {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return { token: null, user: null };
    const parsed = JSON.parse(raw);
    return {
      token: parsed.token || null,
      user: parsed.user || null,
    };
  } catch {
    return { token: null, user: null };
  }
}

export function getAuth() {
  return state;
}

export function getToken() {
  return state.token;
}

export function getUser() {
  return state.user;
}

export function setAuth(token, user) {
  state = { token: token || null, user: user || null };
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors
  }
}

export function clearAuth() {
  state = { token: null, user: null };
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore
  }
}

export function isAdmin() {
  return Boolean(state.user && state.user.role === "admin");
}
