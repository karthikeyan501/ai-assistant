/**
 * AI LifeOS UI Helpers: Theme, Toasts, Modal, Markdown Renderer, Formatting.
 */
const UI = (() => {
  const THEME_KEY = "lifeos_theme";

  function applyTheme(theme) {
    const resolved = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", resolved);
    localStorage.setItem(THEME_KEY, resolved);
    const btn = document.getElementById("themeToggleBtn");
    if (btn) btn.textContent = resolved === "dark" ? "☀ Light" : "🌙 Dark";
  }

  function initTheme(preferred) {
    const saved = preferred || localStorage.getItem(THEME_KEY) || "dark";
    applyTheme(saved);
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    return next;
  }

  function toast(message, type = "info", durationMs = 4000) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.innerHTML = `<span>${escapeHtml(message)}</span>`;
    const close = document.createElement("button");
    close.className = "btn btn-ghost btn-sm";
    close.textContent = "✕";
    close.onclick = () => el.remove();
    el.appendChild(close);
    container.appendChild(el);
    setTimeout(() => el.remove(), durationMs);
  }

  function openModal(title, htmlContent) {
    const backdrop = document.getElementById("modalBackdrop");
    document.getElementById("modalTitle").textContent = title;
    const body = document.getElementById("modalBody");
    body.innerHTML = htmlContent;
    backdrop.classList.add("open");
  }

  function closeModal() {
    const backdrop = document.getElementById("modalBackdrop");
    if (backdrop) backdrop.classList.remove("open");
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderMarkdown(text) {
    if (!text) return "";
    const codeBlocks = [];
    let processed = String(text).replace(/```([\w-]*)\n([\s\S]*?)```/g, (_m, lang, code) => {
      const idx = codeBlocks.length;
      codeBlocks.push(`<pre><code class="lang-${escapeHtml(lang)}">${escapeHtml(code.trimEnd())}</code></pre>`);
      return `@@CODEBLOCK_${idx}@@`;
    });

    processed = escapeHtml(processed);
    // Inline code
    processed = processed.replace(/`([^`]+)`/g, "<code>$1</code>");
    // Headings
    processed = processed.replace(/^### (.*)$/gm, "<h4>$1</h4>");
    processed = processed.replace(/^## (.*)$/gm, "<h3>$1</h3>");
    processed = processed.replace(/^# (.*)$/gm, "<h2>$1</h2>");
    // Bold & italic
    processed = processed.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    processed = processed.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    // Bullet lists
    processed = processed.replace(/(?:^|\n)((?:[-*] .+(?:\n|$))+)/g, (_m, block) => {
      const items = block
        .trim()
        .split("\n")
        .map((line) => `<li>${line.replace(/^[-*] /, "")}</li>`)
        .join("");
      return `<ul>${items}</ul>`;
    });
    // Line breaks
    processed = processed.replace(/\n/g, "<br />");
    // Restore code blocks
    codeBlocks.forEach((html, idx) => {
      processed = processed.replace(`@@CODEBLOCK_${idx}@@`, html);
    });
    return processed;
  }

  function formatDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function toLocalInputValue(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 B";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function emptyState(title, subtitle) {
    return `<div class="empty-state"><h3>${escapeHtml(title)}</h3><p style="margin:0;">${escapeHtml(subtitle)}</p></div>`;
  }

  initTheme();
  return {
    applyTheme,
    initTheme,
    toggleTheme,
    toast,
    openModal,
    closeModal,
    escapeHtml,
    renderMarkdown,
    formatDate,
    toLocalInputValue,
    formatBytes,
    emptyState,
  };
})();
