// Auth + API base for the Malipo gateway. Token is kept in localStorage.

const TOKEN_KEY = 'malipo.token';

export function apiBase() {
  const cfg = typeof window !== 'undefined' ? window.MALIPO : undefined;
  if (cfg && cfg.apiEndpoint) return cfg.apiEndpoint.replace(/\/$/, '');
  if (typeof window !== 'undefined' && window.location?.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:8090`;
  }
  return 'http://localhost:8090';
}

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore storage errors */
  }
}

export function logout() {
  setToken(null);
}

async function post(path, body, { auth = false } = {}) {
  const token = auth ? getToken() : null;
  const res = await fetch(`${apiBase()}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `${res.status} ${res.statusText}`);
  return data;
}

// Login (Malipo mode: gateway authenticates against Malipo, returns a gateway JWT).
export async function login(email, password) {
  const data = await post('/auth/login', { email, password });
  setToken(data.access_token);
  return data.access_token;
}

// 2-step OTP registration (proxied to Malipo).
export const registerRequest = (payload) => post('/auth/register/request', payload);
export const registerValidate = (email, otp) => post('/auth/register/validate', { email, otp });
export const resendOtp = (email, otpChannel) => post('/auth/register/resend', { email, otpChannel });

export async function me() {
  const token = getToken();
  if (!token) return null;
  const res = await fetch(`${apiBase()}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    if (res.status === 401) logout();
    return null;
  }
  return res.json();
}
