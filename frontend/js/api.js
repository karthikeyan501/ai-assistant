/**
 * AI LifeOS API Client
 * Centralized HTTP, Auth, Upload, and SSE Streaming helpers.
 */
const API = (() => {
  const TOKEN_KEY = "lifeos_token";
  const USER_KEY = "lifeos_user";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function getUser() {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function setSession(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }

  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function request(path, options = {}, authRequired = true) {
    const headers = Object.assign({}, options.headers || {});
    if (authRequired) {
      const token = getToken();
      if (!token) {
        window.location.href = "/login.html";
        throw new Error("Authentication required");
      }
      headers["Authorization"] = `Bearer ${token}`;
    }

    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    const res = await fetch(path, { ...options, headers });
    if (res.status === 401 && authRequired) {
      clearSession();
      window.location.href = "/login.html";
      throw new Error("Session expired");
    }

    if (res.status === 204) {
      return null;
    }

    let data = null;
    const text = await res.text();
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = { detail: text };
    }

    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return data;
  }

  function get(path, auth = true) {
    return request(path, { method: "GET" }, auth);
  }

  function post(path, body, auth = true) {
    return request(
      path,
      { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body) },
      auth
    );
  }

  function put(path, body, auth = true) {
    return request(path, { method: "PUT", body: JSON.stringify(body) }, auth);
  }

  function del(path, auth = true) {
    return request(path, { method: "DELETE" }, auth);
  }

  async function streamChat(payload, handlers) {
    const token = getToken();
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(payload),
    });

    if (res.status === 401) {
      clearSession();
      window.location.href = "/login.html";
      throw new Error("Session expired");
    }
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Chat error (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith("data:")) continue;
        const jsonStr = line.slice(5).trim();
        if (!jsonStr) continue;
        const evt = JSON.parse(jsonStr);
        if (evt.type === "meta" && handlers.onMeta) handlers.onMeta(evt);
        if (evt.type === "delta" && handlers.onDelta) handlers.onDelta(evt.text);
        if (evt.type === "done" && handlers.onDone) handlers.onDone(evt);
      }
    }
  }

  return { getToken, getUser, setSession, clearSession, get, post, put, del, streamChat };
})();
