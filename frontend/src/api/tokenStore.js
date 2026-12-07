/**
 * Access token lives in memory only (module-level variable) — never
 * persisted to localStorage, so it can't be read by an injected script via
 * XSS reading storage. Refresh token is persisted to localStorage so the
 * session survives a page reload (trade-off: a real production app would
 * prefer an httpOnly cookie set by the backend for the refresh token; this
 * SPA-only setup uses localStorage since the API is on a separate origin
 * and cookie-based auth would require additional CORS/cookie configuration
 * on the backend).
 */
const REFRESH_TOKEN_KEY = "scheme_portal_refresh_token";
const ROLE_KEY = "scheme_portal_role";

let accessToken = null;

export function getAccessToken() {
  return accessToken;
}

export function setAccessToken(token) {
  accessToken = token;
}

export function getRefreshToken() {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setRefreshToken(token) {
  if (token) localStorage.setItem(REFRESH_TOKEN_KEY, token);
  else localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function getRole() {
  return localStorage.getItem(ROLE_KEY);
}

export function setRole(role) {
  if (role) localStorage.setItem(ROLE_KEY, role);
  else localStorage.removeItem(ROLE_KEY);
}

export function clearSession() {
  accessToken = null;
  setRefreshToken(null);
  setRole(null);
}
