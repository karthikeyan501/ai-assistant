/**
 * AI LifeOS Workspace Controller
 * Connects all 10 application views to the FastAPI backend and Central AI Assistant.
 */
(() => {
  if (!API.getToken()) {
    window.location.href = "/login.html";
    return;
  }

  const state = {
    view: "dashboard",
    user: API.getUser() || {},
    activeConversationId: null,
    conversations: [],
    calendarInstance: null,
    charts: {},
    notifiedReminderIds: new Set(),
  };

  const VIEW_TITLES = {
    dashboard: "Dashboard",
    assistant: "AI Assistant",
    tasks: "Smart Tasks",
    calendar: "Smart Calendar",
    notes: "Notes & Semantic Search",
    documents: "Document Intelligence (RAG)",
    memory: "Personal AI Memory",
    reminders: "Smart Reminders",
    analytics: "Productivity Analytics",
    settings: "Settings & Profile",
  };

  const contentArea = document.getElementById("contentArea");
  const pageTitle = document.getElementById("pageTitle");
  const sidebar = document.getElementById("sidebar");

  // ---------------- Initialization & Navigation ----------------
  async function init() {
    try {
      const me = await API.get("/api/auth/me");
      state.user = me;
      API.setSession(API.getToken(), me);
      if (me.preferences && me.preferences.theme) {
        UI.applyTheme(me.preferences.theme);
      }
      renderUserPill();
    } catch (err) {
      UI.toast("Unable to verify session", "error");
      return;
    }

    bindGlobalEvents();
    await refreshNavBadges();
    await switchView("dashboard");
    setInterval(pollTriggeredReminders, 30000);
  }

  function renderUserPill() {
    const name = state.user.full_name || state.user.username || "User";
    document.getElementById("userDisplayName").textContent = name;
    document.getElementById("userAvatar").textContent = name.charAt(0).toUpperCase();
  }

  function bindGlobalEvents() {
    document.querySelectorAll("#sidebar .nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchView(btn.dataset.view);
        sidebar.classList.remove("open");
      });
    });

    document.getElementById("openSidebarBtn").onclick = () => sidebar.classList.add("open");
    document.getElementById("closeSidebarBtn").onclick = () => sidebar.classList.remove("open");
    document.getElementById("modalCloseBtn").onclick = () => UI.closeModal();
    document.getElementById("modalBackdrop").addEventListener("click", (e) => {
      if (e.target.id === "modalBackdrop") UI.closeModal();
    });

    document.getElementById("quickAiBtn").onclick = () => switchView("assistant");

    document.getElementById("themeToggleBtn").onclick = async () => {
      const next = UI.toggleTheme();
      try {
        const updated = await API.put("/api/auth/me", { preferences: { theme: next } });
        state.user = updated;
        API.setSession(API.getToken(), updated);
      } catch {
        // Non-fatal if offline
      }
    };

    document.getElementById("logoutBtn").onclick = () => {
      API.clearSession();
      window.location.href = "/login.html";
    };
  }

  async function refreshNavBadges() {
    try {
      const overview = await API.get("/api/analytics/overview");
      const taskBadge = document.getElementById("navTaskBadge");
      const remBadge = document.getElementById("navReminderBadge");
      const openTasks = (overview.pending_tasks || 0) + (overview.in_progress_tasks || 0);
      taskBadge.style.display = openTasks > 0 ? "inline-flex" : "none";
      taskBadge.textContent = openTasks;
      remBadge.style.display = overview.scheduled_reminders_count > 0 ? "inline-flex" : "none";
      remBadge.textContent = overview.scheduled_reminders_count;
    } catch {
      // ignore badge error
    }
  }

  async function pollTriggeredReminders() {
    try {
      const triggered = await API.get("/api/reminders?status=triggered");
      for (const r of triggered) {
        if (!state.notifiedReminderIds.has(r.id)) {
          state.notifiedReminderIds.add(r.id);
          UI.toast(`Reminder: ${r.title}`, "warning", 7000);
        }
      }
    } catch {
      // ignore polling error
    }
  }

  async function switchView(viewName) {
    state.view = viewName;
    pageTitle.textContent = VIEW_TITLES[viewName] || "AI LifeOS";

    document.querySelectorAll("#sidebar .nav-item[data-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });

    destroyCharts();
    if (state.calendarInstance) {
      state.calendarInstance.destroy();
      state.calendarInstance = null;
    }

    contentArea.innerHTML = `<div style="display:flex;align-items:center;gap:10px;color:var(--text-secondary);"><span class="spinner"></span> Loading ${UI.escapeHtml(VIEW_TITLES[viewName] || "")}...</div>`;

    try {
      if (viewName === "dashboard") await renderDashboard();
      else if (viewName === "assistant") await renderAssistant();
      else if (viewName === "tasks") await renderTasks();
      else if (viewName === "calendar") await renderCalendar();
      else if (viewName === "notes") await renderNotes();
      else if (viewName === "documents") await renderDocuments();
      else if (viewName === "memory") await renderMemory();
      else if (viewName === "reminders") await renderReminders();
      else if (viewName === "analytics") await renderAnalytics();
      else if (viewName === "settings") await renderSettings();
    } catch (err) {
      contentArea.innerHTML = `<div class="card"><h3>Error loading view</h3><p style="color:#f87171;">${UI.escapeHtml(err.message)}</p></div>`;
    }
  }

  function destroyCharts() {
    Object.values(state.charts).forEach((ch) => {
      try { ch.destroy(); } catch {}
    });
    state.charts = {};
  }

  // ---------------- 1. DASHBOARD VIEW ----------------
  async function renderDashboard() {
    const [overview, report, tasks, events, notes, reminders] = await Promise.all([
      API.get("/api/analytics/overview"),
      API.get("/api/analytics/productivity?days=14"),
      API.get("/api/tasks"),
      API.get("/api/calendar/events"),
      API.get("/api/notes"),
      API.get("/api/reminders"),
    ]);

    const upcomingEvents = events.filter((e) => new Date(e.end_time) >= new Date()).slice(0, 4);
    const recentNotes = notes.slice(0, 4);
    const pendingTasks = tasks.filter((t) => t.status !== "completed" && t.status !== "cancelled").slice(0, 5);
    const activeReminders = reminders.filter((r) => r.status === "scheduled" || r.status === "triggered").slice(0, 4);

    contentArea.innerHTML = `
      <div class="toolbar">
        <div>
          <h2 style="margin:0 0 4px;">Welcome back, ${UI.escapeHtml(state.user.full_name || state.user.username)}</h2>
          <p style="margin:0;color:var(--text-secondary);font-size:0.9rem;">Here is your unified productivity overview across all modules.</p>
        </div>
        <div class="toolbar-group">
          <button class="btn btn-primary btn-sm" id="dashAskAiBtn">✦ Open AI Assistant</button>
          <button class="btn btn-secondary btn-sm" id="dashNewTaskBtn">+ Quick Task</button>
          <button class="btn btn-secondary btn-sm" id="dashNewNoteBtn">+ Quick Note</button>
          <button class="btn btn-secondary btn-sm" id="dashNewEventBtn">+ Quick Event</button>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">Total Tasks</div>
          <div class="stat-value">${overview.total_tasks}</div>
          <div class="stat-sub">${overview.completed_tasks} completed · ${overview.pending_tasks} pending</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Completion Rate</div>
          <div class="stat-value">${overview.completion_rate}%</div>
          <div class="stat-sub">${overview.overdue_tasks} overdue tasks</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Upcoming Events</div>
          <div class="stat-value">${overview.upcoming_events_count}</div>
          <div class="stat-sub">${overview.scheduled_reminders_count} scheduled reminders</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Knowledge &amp; Memory</div>
          <div class="stat-value">${overview.total_notes + overview.total_documents}</div>
          <div class="stat-sub">${overview.total_notes} notes · ${overview.total_documents} docs · ${overview.total_memories} memories</div>
        </div>
      </div>

      <div class="grid-2" style="margin-bottom:18px;">
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">14-Day Productivity Trend</h3>
            <button class="btn btn-ghost btn-sm" data-goto="analytics">Full Analytics →</button>
          </div>
          <canvas id="dashTrendChart" height="190"></canvas>
        </div>

        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Pending Tasks</h3>
            <button class="btn btn-ghost btn-sm" data-goto="tasks">Manage Tasks →</button>
          </div>
          <div class="item-list">
            ${
              pendingTasks.length
                ? pendingTasks
                    .map(
                      (t) => `
                  <div class="list-row">
                    <div class="list-row-main">
                      <div class="list-row-title">${UI.escapeHtml(t.title)}</div>
                      <div class="list-row-meta">
                        <span class="badge badge-${t.priority}">${t.priority}</span>
                        <span>${UI.escapeHtml(t.category)}</span>
                        ${t.due_date ? `<span>Due ${UI.formatDate(t.due_date)}</span>` : ""}
                      </div>
                    </div>
                    <button class="btn btn-success btn-sm dash-complete-task" data-id="${t.id}">Done</button>
                  </div>`
                    )
                    .join("")
                : UI.emptyState("No pending tasks", "Ask AI or click Quick Task to add one.")
            }
          </div>
        </div>
      </div>

      <div class="grid-3">
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Upcoming Events</h3>
            <button class="btn btn-ghost btn-sm" data-goto="calendar">Calendar →</button>
          </div>
          <div class="item-list">
            ${
              upcomingEvents.length
                ? upcomingEvents
                    .map(
                      (e) => `
                  <div class="list-row">
                    <div class="list-row-main">
                      <div class="list-row-title">${UI.escapeHtml(e.title)}</div>
                      <div class="list-row-meta">${UI.formatDate(e.start_time)}</div>
                    </div>
                  </div>`
                    )
                    .join("")
                : UI.emptyState("No upcoming events", "Schedule meetings via Calendar or AI.")
            }
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Recent Notes</h3>
            <button class="btn btn-ghost btn-sm" data-goto="notes">Notes →</button>
          </div>
          <div class="item-list">
            ${
              recentNotes.length
                ? recentNotes
                    .map(
                      (n) => `
                  <div class="list-row">
                    <div class="list-row-main">
                      <div class="list-row-title">${n.is_pinned ? "📌 " : ""}${UI.escapeHtml(n.title)}</div>
                      <div class="list-row-meta">${UI.escapeHtml(n.category)} · ${UI.escapeHtml(n.content.slice(0, 70))}...</div>
                    </div>
                  </div>`
                    )
                    .join("")
                : UI.emptyState("No notes yet", "Capture ideas or save AI answers as notes.")
            }
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Reminders</h3>
            <button class="btn btn-ghost btn-sm" data-goto="reminders">Reminders →</button>
          </div>
          <div class="item-list">
            ${
              activeReminders.length
                ? activeReminders
                    .map(
                      (r) => `
                  <div class="list-row">
                    <div class="list-row-main">
                      <div class="list-row-title">${UI.escapeHtml(r.title)}</div>
                      <div class="list-row-meta">
                        <span class="badge badge-${r.status}">${r.status}</span>
                        <span>${UI.formatDate(r.remind_at)}</span>
                      </div>
                    </div>
                  </div>`
                    )
                    .join("")
                : UI.emptyState("No active reminders", "Set deadline reminders anytime.")
            }
          </div>
        </div>
      </div>
    `;

    document.getElementById("dashAskAiBtn").onclick = () => switchView("assistant");
    document.getElementById("dashNewTaskBtn").onclick = () => openTaskModal(() => renderDashboard());
    document.getElementById("dashNewNoteBtn").onclick = () => openNoteModal(() => renderDashboard());
    document.getElementById("dashNewEventBtn").onclick = () => openEventModal(null, () => renderDashboard());

    contentArea.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.onclick = () => switchView(btn.dataset.goto);
    });

    contentArea.querySelectorAll(".dash-complete-task").forEach((btn) => {
      btn.onclick = async () => {
        await API.put(`/api/tasks/${btn.dataset.id}`, { status: "completed" });
        UI.toast("Task marked completed", "success");
        await refreshNavBadges();
        await renderDashboard();
      };
    });

    renderTrendChart("dashTrendChart", report.daily_trends);
  }

  // ---------------- 2. CENTRAL AI ASSISTANT VIEW ----------------
  async function renderAssistant() {
    state.conversations = await API.get("/api/chat/conversations");
    if (!state.activeConversationId && state.conversations.length > 0) {
      state.activeConversationId = state.conversations[0].id;
    }

    contentArea.innerHTML = `
      <div class="chat-layout">
        <div class="card chat-sessions">
          <button id="newChatBtn" class="btn btn-primary btn-block btn-sm" type="button">+ New Conversation</button>
          <input id="chatSearchInput" type="search" class="form-control" style="margin-top:10px;padding:8px 10px;font-size:0.84rem;" placeholder="Search chats..." />
          <div id="chatSessionsList" class="chat-sessions-list"></div>
        </div>

        <div class="card chat-main">
          <div class="chat-header">
            <div>
              <strong id="activeChatTitle">AI LifeOS Assistant</strong>
              <div style="font-size:0.78rem;color:var(--text-secondary);">Connected to Tasks, Calendar, Notes, RAG Documents, Memory, Reminders &amp; Analytics</div>
            </div>
            <button id="clearChatBtn" class="btn btn-ghost btn-sm" type="button">Clear / Delete</button>
          </div>

          <div id="chatMessages" class="chat-messages"></div>

          <div style="padding:0 18px 8px;">
            <div class="quick-prompts">
              <button class="quick-prompt-chip" data-prompt="Show my pending tasks and upcoming events">📋 Pending tasks &amp; events</button>
              <button class="quick-prompt-chip" data-prompt="Create a high-priority task for tomorrow: Review Q4 Architecture">➕ Create task</button>
              <button class="quick-prompt-chip" data-prompt="Show my weekly productivity report">📊 Productivity report</button>
              <button class="quick-prompt-chip" data-prompt="Remember that I prefer Python and concise bullet-point answers">🧠 Save preference</button>
            </div>
          </div>

          <form id="chatForm" class="chat-composer">
            <textarea id="chatInput" class="form-control" rows="1" placeholder="Ask AI LifeOS to create tasks, schedule meetings, search notes, query PDFs, or analyze productivity..."></textarea>
            <button id="chatSendBtn" type="submit" class="btn btn-primary">Send</button>
          </form>
        </div>
      </div>
    `;

    renderConversationList();
    if (state.activeConversationId) {
      await loadChatHistory(state.activeConversationId);
    } else {
      renderEmptyChatWelcome();
    }

    document.getElementById("newChatBtn").onclick = () => {
      state.activeConversationId = null;
      renderConversationList();
      renderEmptyChatWelcome();
      document.getElementById("chatInput").focus();
    };

    document.getElementById("chatSearchInput").addEventListener("input", async (e) => {
      const q = e.target.value.trim();
      state.conversations = await API.get(`/api/chat/conversations${q ? `?search=${encodeURIComponent(q)}` : ""}`);
      renderConversationList();
    });

    document.getElementById("clearChatBtn").onclick = async () => {
      if (!state.activeConversationId) {
        renderEmptyChatWelcome();
        return;
      }
      await API.del(`/api/chat/conversations/${state.activeConversationId}`);
      UI.toast("Conversation deleted", "info");
      state.activeConversationId = null;
      state.conversations = await API.get("/api/chat/conversations");
      renderConversationList();
      renderEmptyChatWelcome();
    };

    contentArea.querySelectorAll(".quick-prompt-chip").forEach((chip) => {
      chip.onclick = () => {
        document.getElementById("chatInput").value = chip.dataset.prompt;
        document.getElementById("chatForm").dispatchEvent(new Event("submit"));
      };
    });

    const inputEl = document.getElementById("chatInput");
    inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        document.getElementById("chatForm").dispatchEvent(new Event("submit"));
      }
    });

    document.getElementById("chatForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = inputEl.value.trim();
      if (!text) return;
      inputEl.value = "";
      await sendChatMessage(text);
    });
  }

  function renderConversationList() {
    const list = document.getElementById("chatSessionsList");
    if (!list) return;
    if (!state.conversations.length) {
      list.innerHTML = `<div style="font-size:0.82rem;color:var(--text-muted);padding:12px;">No conversations yet.</div>`;
      return;
    }
    list.innerHTML = state.conversations
      .map(
        (c) => `
        <button class="session-item ${c.id === state.activeConversationId ? "active" : ""}" data-conv-id="${c.id}" type="button">
          <span class="session-title">${UI.escapeHtml(c.title)}</span>
        </button>`
      )
      .join("");

    list.querySelectorAll(".session-item").forEach((btn) => {
      btn.onclick = async () => {
        state.activeConversationId = Number(btn.dataset.convId);
        renderConversationList();
        await loadChatHistory(state.activeConversationId);
      };
    });
  }

  function renderEmptyChatWelcome() {
    document.getElementById("activeChatTitle").textContent = "New Conversation";
    document.getElementById("chatMessages").innerHTML = UI.emptyState(
      "Ask AI LifeOS anything",
      "Control tasks, calendar, notes, documents, reminders, memory, and analytics in natural language."
    );
  }

  async function loadChatHistory(convId) {
    const conv = state.conversations.find((c) => c.id === convId);
    document.getElementById("activeChatTitle").textContent = conv ? conv.title : "Conversation";
    const msgs = await API.get(`/api/chat/history/${convId}`);
    const container = document.getElementById("chatMessages");
    container.innerHTML = "";
    if (!msgs.length) {
      renderEmptyChatWelcome();
      return;
    }
    for (const m of msgs) {
      const meta = m.tool_calls || {};
      appendChatBubble(m.role, m.content, {
        tools: meta.tools || [],
        pendingConfirmations: meta.pending_confirmations || [],
        references: meta.references || [],
      });
    }
    container.scrollTop = container.scrollHeight;
  }

  function appendChatBubble(role, content, meta = {}) {
    const container = document.getElementById("chatMessages");
    const empty = container.querySelector(".empty-state");
    if (empty) empty.remove();

    const bubble = document.createElement("div");
    bubble.className = `chat-bubble ${role === "user" ? "user" : "assistant"}`;

    if (role !== "user" && meta.tools && meta.tools.length) {
      const pills = document.createElement("div");
      pills.className = "tool-pills";
      for (const t of meta.tools) {
        const span = document.createElement("span");
        span.className = "tool-pill";
        span.textContent = `⚙ ${t.tool_name} (${t.status})`;
        pills.appendChild(span);
      }
      bubble.appendChild(pills);
    }

    const bodyEl = document.createElement("div");
    bodyEl.className = "chat-body";
    bodyEl.innerHTML = role === "user" ? UI.escapeHtml(content).replace(/\n/g, "<br />") : UI.renderMarkdown(content);
    bubble.appendChild(bodyEl);

    if (role !== "user" && meta.references && meta.references.length) {
      const refsDiv = document.createElement("div");
      refsDiv.style.cssText = "margin-top:8px;font-size:0.78rem;color:var(--text-secondary);border-top:1px solid var(--border-subtle);padding-top:6px;";
      refsDiv.innerHTML = `<strong>Document References:</strong> ` + meta.references
        .map((r) => `${UI.escapeHtml(r.document_name)} (p.${r.page_number || "?"}, chunk ${r.chunk_index})`)
        .join(" · ");
      bubble.appendChild(refsDiv);
    }

    if (role !== "user" && meta.pendingConfirmations && meta.pendingConfirmations.length) {
      for (const conf of meta.pendingConfirmations) {
        const box = document.createElement("div");
        box.className = "confirm-box";
        box.innerHTML = `
          <div style="font-weight:600;margin-bottom:6px;">Confirmation Required: ${UI.escapeHtml(conf.summary)}</div>
          <div style="display:flex;gap:8px;">
            <button class="btn btn-danger btn-sm conf-approve" data-id="${conf.confirmation_id}" type="button">Confirm Action</button>
            <button class="btn btn-secondary btn-sm conf-reject" data-id="${conf.confirmation_id}" type="button">Cancel</button>
          </div>
        `;
        box.querySelector(".conf-approve").onclick = (e) => handleConfirmDecision(conf.confirmation_id, true, e.target.closest(".confirm-box"));
        box.querySelector(".conf-reject").onclick = (e) => handleConfirmDecision(conf.confirmation_id, false, e.target.closest(".confirm-box"));
        bubble.appendChild(box);
      }
    }

    if (role !== "user" && content && content.length > 10) {
      const actions = document.createElement("div");
      actions.style.cssText = "margin-top:8px;display:flex;gap:8px;";
      const saveBtn = document.createElement("button");
      saveBtn.className = "btn btn-ghost btn-sm";
      saveBtn.style.padding = "2px 8px";
      saveBtn.textContent = "📝 Save as Note";
      saveBtn.onclick = async () => {
        await API.post("/api/notes", {
          title: `AI Insight — ${new Date().toLocaleDateString()}`,
          content,
          category: "ai-notes",
          source: "ai_chat",
        });
        UI.toast("Saved response to Notes", "success");
      };
      actions.appendChild(saveBtn);
      bubble.appendChild(actions);
    }

    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
    return { bubble, bodyEl };
  }

  async function handleConfirmDecision(confirmationId, approved, boxEl) {
    boxEl.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      const res = await API.post("/api/chat/confirm", {
        confirmation_id: confirmationId,
        approved,
      });
      boxEl.innerHTML = `<em>${approved ? "Confirmed" : "Cancelled"}</em>`;
      appendChatBubble("assistant", res.reply, { tools: res.tool_executions });
      await refreshNavBadges();
    } catch (err) {
      UI.toast(err.message, "error");
    }
  }

  async function sendChatMessage(messageText) {
    const sendBtn = document.getElementById("chatSendBtn");
    sendBtn.disabled = true;
    appendChatBubble("user", messageText);

    const container = document.getElementById("chatMessages");
    const loadingBubble = document.createElement("div");
    loadingBubble.className = "chat-bubble assistant";
    loadingBubble.innerHTML = `<div class="typing-dots"><span></span><span></span><span></span></div>`;
    container.appendChild(loadingBubble);
    container.scrollTop = container.scrollHeight;

    let streamMeta = {};
    let streamedText = "";
    let activeBubble = null;

    try {
      await API.streamChat(
        { message: messageText, conversation_id: state.activeConversationId, stream: true },
        {
          onMeta: (meta) => {
            loadingBubble.remove();
            streamMeta = {
              tools: meta.tool_executions || [],
              pendingConfirmations: meta.pending_confirmations || [],
              references: meta.references || [],
            };
            state.activeConversationId = meta.conversation_id;
            document.getElementById("activeChatTitle").textContent = meta.conversation_title;
            activeBubble = appendChatBubble("assistant", "", streamMeta);
          },
          onDelta: (chunk) => {
            streamedText += chunk;
            if (activeBubble) {
              activeBubble.bodyEl.innerHTML = UI.renderMarkdown(streamedText);
              container.scrollTop = container.scrollHeight;
            }
          },
          onDone: async () => {
            if (activeBubble && !streamedText) {
              activeBubble.bodyEl.innerHTML = UI.renderMarkdown("Done.");
            }
            state.conversations = await API.get("/api/chat/conversations");
            renderConversationList();
            await refreshNavBadges();
          },
        }
      );
    } catch (err) {
      loadingBubble.remove();
      appendChatBubble("assistant", `**Error:** ${err.message}`);
      UI.toast(err.message, "error");
    } finally {
      sendBtn.disabled = false;
    }
  }

  // ---------------- 3. SMART TASKS VIEW ----------------
  async function renderTasks() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <input id="taskSearch" type="search" class="form-control" placeholder="Search tasks..." />
          <select id="taskStatusFilter" class="form-control">
            <option value="">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <select id="taskPriorityFilter" class="form-control">
            <option value="">All Priorities</option>
            <option value="urgent">Urgent</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>
        <button id="newTaskBtn" class="btn btn-primary" type="button">+ New Task</button>
      </div>
      <div id="taskStatsRow" class="stats-grid"></div>
      <div id="taskList" class="item-list"></div>
    `;

    async function loadTasks() {
      const params = new URLSearchParams();
      const s = document.getElementById("taskStatusFilter").value;
      const p = document.getElementById("taskPriorityFilter").value;
      const q = document.getElementById("taskSearch").value.trim();
      if (s) params.set("status", s);
      if (p) params.set("priority", p);
      if (q) params.set("search", q);

      const [tasks, stats] = await Promise.all([
        API.get(`/api/tasks?${params.toString()}`),
        API.get("/api/tasks/stats"),
      ]);

      document.getElementById("taskStatsRow").innerHTML = `
        <div class="stat-card"><div class="stat-label">Total</div><div class="stat-value">${stats.total}</div></div>
        <div class="stat-card"><div class="stat-label">Pending</div><div class="stat-value">${stats.pending}</div></div>
        <div class="stat-card"><div class="stat-label">Completed</div><div class="stat-value">${stats.completed}</div></div>
        <div class="stat-card"><div class="stat-label">Overdue</div><div class="stat-value" style="color:${stats.overdue ? "#f87171" : "inherit"}">${stats.overdue}</div></div>
      `;

      const listEl = document.getElementById("taskList");
      if (!tasks.length) {
        listEl.innerHTML = UI.emptyState("No tasks found", "Create a new task or adjust your filters.");
        return;
      }

      listEl.innerHTML = tasks
        .map(
          (t) => `
        <div class="list-row">
          <div class="list-row-main">
            <div class="list-row-title" style="${t.status === "completed" ? "text-decoration:line-through;opacity:0.65;" : ""}">${UI.escapeHtml(t.title)}</div>
            ${t.description ? `<p style="margin:4px 0 8px;font-size:0.86rem;color:var(--text-secondary);">${UI.escapeHtml(t.description)}</p>` : ""}
            <div class="list-row-meta">
              <span class="badge badge-${t.status}">${t.status.replace("_", " ")}</span>
              <span class="badge badge-${t.priority}">${t.priority}</span>
              <span>Category: ${UI.escapeHtml(t.category)}</span>
              ${t.due_date ? `<span>Due: ${UI.formatDate(t.due_date)}</span>` : ""}
            </div>
          </div>
          <div class="toolbar-group">
            ${
              t.status !== "completed"
                ? `<button class="btn btn-success btn-sm task-done-btn" data-id="${t.id}">Complete</button>`
                : `<button class="btn btn-secondary btn-sm task-reopen-btn" data-id="${t.id}">Reopen</button>`
            }
            <button class="btn btn-secondary btn-sm task-edit-btn" data-id="${t.id}">Edit</button>
            <button class="btn btn-danger btn-sm task-del-btn" data-id="${t.id}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      listEl.querySelectorAll(".task-done-btn").forEach((b) => {
        b.onclick = async () => {
          await API.put(`/api/tasks/${b.dataset.id}`, { status: "completed" });
          UI.toast("Task completed", "success");
          await refreshNavBadges();
          await loadTasks();
        };
      });
      listEl.querySelectorAll(".task-reopen-btn").forEach((b) => {
        b.onclick = async () => {
          await API.put(`/api/tasks/${b.dataset.id}`, { status: "pending" });
          await refreshNavBadges();
          await loadTasks();
        };
      });
      listEl.querySelectorAll(".task-edit-btn").forEach((b) => {
        b.onclick = () => {
          const item = tasks.find((x) => x.id === Number(b.dataset.id));
          openTaskModal(async () => {
            await refreshNavBadges();
            await loadTasks();
          }, item);
        };
      });
      listEl.querySelectorAll(".task-del-btn").forEach((b) => {
        b.onclick = async () => {
          await API.del(`/api/tasks/${b.dataset.id}`);
          UI.toast("Task deleted", "info");
          await refreshNavBadges();
          await loadTasks();
        };
      });
    }

    document.getElementById("newTaskBtn").onclick = () =>
      openTaskModal(async () => {
        await refreshNavBadges();
        await loadTasks();
      });
    document.getElementById("taskStatusFilter").onchange = loadTasks;
    document.getElementById("taskPriorityFilter").onchange = loadTasks;
    document.getElementById("taskSearch").oninput = loadTasks;

    await loadTasks();
  }

  function openTaskModal(onSaved, existing = null) {
    UI.openModal(
      existing ? "Edit Task" : "Create Task",
      `
      <form id="taskModalForm">
        <div class="form-group">
          <label>Title</label>
          <input id="mTaskTitle" class="form-control" required value="${existing ? UI.escapeHtml(existing.title) : ""}" />
        </div>
        <div class="form-group">
          <label>Description</label>
          <textarea id="mTaskDesc" class="form-control">${existing && existing.description ? UI.escapeHtml(existing.description) : ""}</textarea>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Priority</label>
            <select id="mTaskPriority" class="form-control">
              ${["low", "medium", "high", "urgent"]
                .map((p) => `<option value="${p}" ${existing && existing.priority === p ? "selected" : !existing && p === "medium" ? "selected" : ""}>${p}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group">
            <label>Status</label>
            <select id="mTaskStatus" class="form-control">
              ${["pending", "in_progress", "completed", "cancelled"]
                .map((s) => `<option value="${s}" ${existing && existing.status === s ? "selected" : ""}>${s}</option>`)
                .join("")}
            </select>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Category</label>
            <input id="mTaskCategory" class="form-control" value="${existing ? UI.escapeHtml(existing.category) : "general"}" />
          </div>
          <div class="form-group">
            <label>Due Date</label>
            <input id="mTaskDue" type="datetime-local" class="form-control" value="${existing && existing.due_date ? UI.toLocalInputValue(existing.due_date) : ""}" />
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-secondary" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${existing ? "Save Changes" : "Create Task"}</button>
        </div>
      </form>
    `
    );

    document.getElementById("taskModalForm").onsubmit = async (e) => {
      e.preventDefault();
      const dueVal = document.getElementById("mTaskDue").value;
      const payload = {
        title: document.getElementById("mTaskTitle").value.trim(),
        description: document.getElementById("mTaskDesc").value.trim() || null,
        priority: document.getElementById("mTaskPriority").value,
        status: document.getElementById("mTaskStatus").value,
        category: document.getElementById("mTaskCategory").value.trim() || "general",
        due_date: dueVal ? new Date(dueVal).toISOString() : null,
      };
      try {
        if (existing) {
          await API.put(`/api/tasks/${existing.id}`, payload);
          UI.toast("Task updated", "success");
        } else {
          await API.post("/api/tasks", payload);
          UI.toast("Task created", "success");
        }
        UI.closeModal();
        await onSaved();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  // ---------------- 4. SMART CALENDAR VIEW ----------------
  async function renderCalendar() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <p style="margin:0;color:var(--text-secondary);">Switch between Month, Week, and Day views. Click any date or event to manage schedule &amp; conflicts.</p>
        <button id="newEventBtn" class="btn btn-primary" type="button">+ New Event</button>
      </div>
      <div class="card">
        <div id="calendarEl"></div>
      </div>
    `;

    const events = await API.get("/api/calendar/events");
    const calEl = document.getElementById("calendarEl");

    if (typeof FullCalendar !== "undefined") {
      state.calendarInstance = new FullCalendar.Calendar(calEl, {
        initialView: "dayGridMonth",
        headerToolbar: {
          left: "prev,next today",
          center: "title",
          right: "dayGridMonth,timeGridWeek,timeGridDay",
        },
        events: events.map((ev) => ({
          id: String(ev.id),
          title: ev.title,
          start: ev.start_time,
          end: ev.end_time,
          allDay: ev.all_day,
          extendedProps: ev,
        })),
        dateClick: (info) => {
          const start = new Date(info.dateStr);
          const end = new Date(start.getTime() + 3600000);
          openEventModal(null, () => renderCalendar(), { start, end });
        },
        eventClick: (info) => {
          openEventModal(info.event.extendedProps, () => renderCalendar());
        },
      });
      state.calendarInstance.render();
    } else {
      calEl.innerHTML = events.length
        ? events
            .map(
              (ev) => `<div class="list-row" style="margin-bottom:8px;">
                <div><strong>${UI.escapeHtml(ev.title)}</strong><div class="list-row-meta">${UI.formatDate(ev.start_time)} → ${UI.formatDate(ev.end_time)}</div></div>
              </div>`
            )
            .join("")
        : UI.emptyState("No events scheduled", "Create an event to get started.");
    }

    document.getElementById("newEventBtn").onclick = () => openEventModal(null, () => renderCalendar());
  }

  function openEventModal(existing, onSaved, defaultRange = null) {
    const startDefault = existing
      ? UI.toLocalInputValue(existing.start_time)
      : defaultRange
      ? UI.toLocalInputValue(defaultRange.start.toISOString())
      : UI.toLocalInputValue(new Date().toISOString());
    const endDefault = existing
      ? UI.toLocalInputValue(existing.end_time)
      : defaultRange
      ? UI.toLocalInputValue(defaultRange.end.toISOString())
      : UI.toLocalInputValue(new Date(Date.now() + 3600000).toISOString());

    UI.openModal(
      existing ? "Edit Event" : "Schedule Event",
      `
      <form id="eventModalForm">
        <div class="form-group">
          <label>Event Title</label>
          <input id="mEvTitle" class="form-control" required value="${existing ? UI.escapeHtml(existing.title) : ""}" />
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Start Time</label>
            <input id="mEvStart" type="datetime-local" class="form-control" required value="${startDefault}" />
          </div>
          <div class="form-group">
            <label>End Time</label>
            <input id="mEvEnd" type="datetime-local" class="form-control" required value="${endDefault}" />
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Location</label>
            <input id="mEvLoc" class="form-control" value="${existing && existing.location ? UI.escapeHtml(existing.location) : ""}" />
          </div>
          <div class="form-group">
            <label>Category</label>
            <input id="mEvCat" class="form-control" value="${existing ? UI.escapeHtml(existing.category) : "meeting"}" />
          </div>
        </div>
        <div class="form-group">
          <label>Description</label>
          <textarea id="mEvDesc" class="form-control">${existing && existing.description ? UI.escapeHtml(existing.description) : ""}</textarea>
        </div>
        <div style="display:flex;justify-content:space-between;gap:10px;">
          ${existing ? `<button type="button" id="mEvDeleteBtn" class="btn btn-danger">Delete Event</button>` : `<span></span>`}
          <div style="display:flex;gap:10px;">
            <button type="button" class="btn btn-secondary" onclick="UI.closeModal()">Cancel</button>
            <button type="submit" class="btn btn-primary">${existing ? "Save Event" : "Create Event"}</button>
          </div>
        </div>
      </form>
    `
    );

    if (existing) {
      document.getElementById("mEvDeleteBtn").onclick = async () => {
        await API.del(`/api/calendar/events/${existing.id}`);
        UI.toast("Event deleted", "info");
        UI.closeModal();
        await onSaved();
      };
    }

    document.getElementById("eventModalForm").onsubmit = async (e) => {
      e.preventDefault();
      const payload = {
        title: document.getElementById("mEvTitle").value.trim(),
        start_time: new Date(document.getElementById("mEvStart").value).toISOString(),
        end_time: new Date(document.getElementById("mEvEnd").value).toISOString(),
        location: document.getElementById("mEvLoc").value.trim() || null,
        category: document.getElementById("mEvCat").value.trim() || "general",
        description: document.getElementById("mEvDesc").value.trim() || null,
      };
      try {
        const res = existing
          ? await API.put(`/api/calendar/events/${existing.id}`, payload)
          : await API.post("/api/calendar/events", payload);
        if (res.conflicts && res.conflicts.length) {
          UI.toast(`Saved with ${res.conflicts.length} schedule conflict(s)!`, "warning", 6000);
        } else {
          UI.toast(existing ? "Event updated" : "Event scheduled", "success");
        }
        UI.closeModal();
        await onSaved();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  // ---------------- 5. NOTES MANAGEMENT VIEW ----------------
  async function renderNotes() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <input id="noteSearch" type="search" class="form-control" placeholder="Search notes..." />
          <label style="display:flex;align-items:center;gap:6px;font-size:0.86rem;cursor:pointer;">
            <input id="noteSemanticToggle" type="checkbox" checked /> Semantic Search
          </label>
          <label style="display:flex;align-items:center;gap:6px;font-size:0.86rem;cursor:pointer;">
            <input id="notePinnedToggle" type="checkbox" /> Pinned Only
          </label>
        </div>
        <button id="newNoteBtn" class="btn btn-primary" type="button">+ New Note</button>
      </div>
      <div id="notesGrid" class="grid-3"></div>
    `;

    async function loadNotes() {
      const q = document.getElementById("noteSearch").value.trim();
      const semantic = document.getElementById("noteSemanticToggle").checked;
      const pinned = document.getElementById("notePinnedToggle").checked;
      const params = new URLSearchParams();
      if (q) {
        params.set("search", q);
        if (semantic) params.set("semantic", "true");
      }
      if (pinned) params.set("pinned_only", "true");

      const notes = await API.get(`/api/notes?${params.toString()}`);
      const grid = document.getElementById("notesGrid");
      if (!notes.length) {
        grid.innerHTML = UI.emptyState("No notes found", "Create your first note or search with a different query.");
        return;
      }

      grid.innerHTML = notes
        .map(
          (n) => `
        <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;gap:12px;">
          <div>
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
              <h3 class="card-title">${n.is_pinned ? "📌 " : ""}${UI.escapeHtml(n.title)}</h3>
              <span class="badge badge-scheduled">${UI.escapeHtml(n.category)}</span>
            </div>
            <div style="margin:10px 0;font-size:0.88rem;color:var(--text-secondary);max-height:140px;overflow:hidden;">
              ${UI.renderMarkdown(n.content.slice(0, 320))}${n.content.length > 320 ? "..." : ""}
            </div>
            ${
              n.summary
                ? `<div style="padding:10px;border-radius:8px;background:var(--accent-soft);font-size:0.82rem;margin-top:8px;"><strong>AI Summary:</strong><br/>${UI.renderMarkdown(n.summary)}</div>`
                : ""
            }
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;border-top:1px solid var(--border-subtle);padding-top:10px;">
            <button class="btn btn-secondary btn-sm note-pin-btn" data-id="${n.id}" data-pinned="${n.is_pinned}">${n.is_pinned ? "Unpin" : "Pin"}</button>
            <button class="btn btn-secondary btn-sm note-sum-btn" data-id="${n.id}">Summarize</button>
            <button class="btn btn-secondary btn-sm note-edit-btn" data-id="${n.id}">Edit</button>
            <button class="btn btn-danger btn-sm note-del-btn" data-id="${n.id}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      grid.querySelectorAll(".note-pin-btn").forEach((b) => {
        b.onclick = async () => {
          const isPinned = b.dataset.pinned === "true";
          await API.put(`/api/notes/${b.dataset.id}`, { is_pinned: !isPinned });
          await loadNotes();
        };
      });
      grid.querySelectorAll(".note-sum-btn").forEach((b) => {
        b.onclick = async () => {
          b.disabled = true;
          b.textContent = "Summarizing...";
          try {
            await API.post(`/api/notes/${b.dataset.id}/summarize`, {});
            UI.toast("Note summarized", "success");
            await loadNotes();
          } catch (err) {
            UI.toast(err.message, "error");
            b.disabled = false;
            b.textContent = "Summarize";
          }
        };
      });
      grid.querySelectorAll(".note-edit-btn").forEach((b) => {
        b.onclick = () => {
          const note = notes.find((x) => x.id === Number(b.dataset.id));
          openNoteModal(loadNotes, note);
        };
      });
      grid.querySelectorAll(".note-del-btn").forEach((b) => {
        b.onclick = async () => {
          await API.del(`/api/notes/${b.dataset.id}`);
          UI.toast("Note deleted", "info");
          await loadNotes();
        };
      });
    }

    document.getElementById("newNoteBtn").onclick = () => openNoteModal(loadNotes);
    document.getElementById("noteSearch").oninput = loadNotes;
    document.getElementById("noteSemanticToggle").onchange = loadNotes;
    document.getElementById("notePinnedToggle").onchange = loadNotes;
    await loadNotes();
  }

  function openNoteModal(onSaved, existing = null) {
    UI.openModal(
      existing ? "Edit Note" : "New Note",
      `
      <form id="noteModalForm">
        <div class="form-group">
          <label>Title</label>
          <input id="mNoteTitle" class="form-control" required value="${existing ? UI.escapeHtml(existing.title) : ""}" />
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Category</label>
            <input id="mNoteCat" class="form-control" value="${existing ? UI.escapeHtml(existing.category) : "general"}" />
          </div>
          <div class="form-group">
            <label>Tags (comma-separated)</label>
            <input id="mNoteTags" class="form-control" value="${existing && existing.tags ? UI.escapeHtml(existing.tags.join(", ")) : ""}" />
          </div>
        </div>
        <div class="form-group">
          <label>Content (Markdown supported)</label>
          <textarea id="mNoteContent" class="form-control" rows="6" required>${existing ? UI.escapeHtml(existing.content) : ""}</textarea>
        </div>
        <label style="display:flex;align-items:center;gap:8px;margin-bottom:16px;font-size:0.88rem;">
          <input id="mNotePinned" type="checkbox" ${existing && existing.is_pinned ? "checked" : ""} /> Pin to top
        </label>
        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-secondary" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${existing ? "Save Note" : "Create Note"}</button>
        </div>
      </form>
    `
    );

    document.getElementById("noteModalForm").onsubmit = async (e) => {
      e.preventDefault();
      const tags = document
        .getElementById("mNoteTags")
        .value.split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const payload = {
        title: document.getElementById("mNoteTitle").value.trim(),
        category: document.getElementById("mNoteCat").value.trim() || "general",
        tags,
        content: document.getElementById("mNoteContent").value,
        is_pinned: document.getElementById("mNotePinned").checked,
      };
      try {
        if (existing) {
          await API.put(`/api/notes/${existing.id}`, payload);
          UI.toast("Note updated", "success");
        } else {
          await API.post("/api/notes", payload);
          UI.toast("Note created", "success");
        }
        UI.closeModal();
        await onSaved();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  // ---------------- 6. DOCUMENT INTELLIGENCE (RAG) VIEW ----------------
  async function renderDocuments() {
    contentArea.innerHTML = `
      <div class="card" style="margin-bottom:18px;">
        <div class="card-header">
          <h3 class="card-title">Upload PDF or TXT for RAG Intelligence</h3>
        </div>
        <form id="docUploadForm" style="display:flex;flex-wrap:wrap;gap:12px;align-items:center;">
          <input id="docFileInput" type="file" accept=".pdf,.txt" class="form-control" style="max-width:360px;" required />
          <button id="docUploadBtn" type="submit" class="btn btn-primary">Upload &amp; Index</button>
        </form>
      </div>

      <div class="card" style="margin-bottom:18px;">
        <div class="card-header">
          <h3 class="card-title">Semantic Search Across All Documents</h3>
        </div>
        <form id="docSearchForm" style="display:flex;gap:10px;margin-bottom:12px;">
          <input id="docSearchInput" class="form-control" placeholder="Search for concepts, clauses, or keywords across all uploaded files..." />
          <button class="btn btn-secondary" type="submit">Search</button>
        </form>
        <div id="docSearchResults"></div>
      </div>

      <div id="docsList" class="item-list"></div>
    `;

    async function loadDocs() {
      const docs = await API.get("/api/documents");
      const list = document.getElementById("docsList");
      if (!docs.length) {
        list.innerHTML = UI.emptyState("No documents uploaded", "Upload a PDF or TXT file to extract text, index embeddings, and ask grounded questions.");
        return;
      }

      list.innerHTML = docs
        .map(
          (d) => `
        <div class="list-row">
          <div class="list-row-main">
            <div class="list-row-title">📄 ${UI.escapeHtml(d.original_filename)}</div>
            <div class="list-row-meta">
              <span class="badge badge-completed">${d.file_type.toUpperCase()}</span>
              <span>${UI.formatBytes(d.file_size)}</span>
              <span>${d.page_count} page(s)</span>
              <span>${d.chunk_count} vector chunks</span>
              <span>Uploaded ${UI.formatDate(d.created_at)}</span>
            </div>
            ${
              d.summary
                ? `<div style="margin-top:10px;padding:10px;border-radius:8px;background:var(--bg-elevated);font-size:0.86rem;"><strong>Summary:</strong><br/>${UI.renderMarkdown(d.summary)}</div>`
                : ""
            }
          </div>
          <div class="toolbar-group">
            <button class="btn btn-primary btn-sm doc-ask-btn" data-id="${d.id}" data-name="${UI.escapeHtml(d.original_filename)}">Ask AI</button>
            <button class="btn btn-secondary btn-sm doc-sum-btn" data-id="${d.id}">Summarize</button>
            <button class="btn btn-danger btn-sm doc-del-btn" data-id="${d.id}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      list.querySelectorAll(".doc-ask-btn").forEach((b) => {
        b.onclick = () => openDocumentAskModal(Number(b.dataset.id), b.dataset.name);
      });
      list.querySelectorAll(".doc-sum-btn").forEach((b) => {
        b.onclick = async () => {
          b.disabled = true;
          b.textContent = "Summarizing...";
          try {
            await API.post(`/api/documents/${b.dataset.id}/summarize`, {});
            UI.toast("Document summarized", "success");
            await loadDocs();
          } catch (err) {
            UI.toast(err.message, "error");
            b.disabled = false;
            b.textContent = "Summarize";
          }
        };
      });
      list.querySelectorAll(".doc-del-btn").forEach((b) => {
        b.onclick = async () => {
          await API.del(`/api/documents/${b.dataset.id}`);
          UI.toast("Document deleted", "info");
          await loadDocs();
        };
      });
    }

    document.getElementById("docUploadForm").onsubmit = async (e) => {
      e.preventDefault();
      const fileInput = document.getElementById("docFileInput");
      if (!fileInput.files.length) return;
      const btn = document.getElementById("docUploadBtn");
      btn.disabled = true;
      btn.textContent = "Processing...";
      try {
        const fd = new FormData();
        fd.append("file", fileInput.files[0]);
        await API.post("/api/documents/upload", fd);
        UI.toast("Document processed and indexed in ChromaDB", "success");
        fileInput.value = "";
        await loadDocs();
      } catch (err) {
        UI.toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Upload & Index";
      }
    };

    document.getElementById("docSearchForm").onsubmit = async (e) => {
      e.preventDefault();
      const q = document.getElementById("docSearchInput").value.trim();
      if (!q) return;
      const refs = await API.get(`/api/documents/search?q=${encodeURIComponent(q)}`);
      const out = document.getElementById("docSearchResults");
      if (!refs.length) {
        out.innerHTML = `<p style="color:var(--text-secondary);font-size:0.86rem;">No matching document excerpts found.</p>`;
        return;
      }
      out.innerHTML = refs
        .map(
          (r) => `
        <div style="padding:10px;border-radius:8px;background:var(--bg-elevated);margin-bottom:8px;font-size:0.85rem;">
          <div style="font-weight:600;margin-bottom:4px;">${UI.escapeHtml(r.document_name)} · Page ${r.page_number || "?"} · Chunk ${r.chunk_index} ${r.score !== null ? `(score ${r.score})` : ""}</div>
          <div style="color:var(--text-secondary);">${UI.escapeHtml(r.excerpt)}</div>
        </div>`
        )
        .join("");
    };

    await loadDocs();
  }

  function openDocumentAskModal(docId, docName) {
    UI.openModal(
      `Ask: ${docName}`,
      `
      <form id="docAskForm">
        <div class="form-group">
          <label>Question</label>
          <input id="docQuestionInput" class="form-control" placeholder="What are the key requirements or deadlines mentioned?" required />
        </div>
        <button id="docAskSubmit" type="submit" class="btn btn-primary btn-block">Ask Document</button>
      </form>
      <div id="docAnswerBox" style="margin-top:16px;"></div>
    `
    );

    document.getElementById("docAskForm").onsubmit = async (e) => {
      e.preventDefault();
      const btn = document.getElementById("docAskSubmit");
      const box = document.getElementById("docAnswerBox");
      btn.disabled = true;
      btn.textContent = "Retrieving & Answering...";
      box.innerHTML = "";
      try {
        const res = await API.post(`/api/documents/${docId}/ask`, {
          question: document.getElementById("docQuestionInput").value.trim(),
        });
        box.innerHTML = `
          <div style="padding:12px;border-radius:8px;background:var(--bg-elevated);">
            <div style="margin-bottom:8px;">
              <span class="badge ${res.supported_by_document ? "badge-completed" : "badge-pending"}">
                ${res.supported_by_document ? "Supported by Document" : "Not Fully Supported in Document"}
              </span>
            </div>
            <div>${UI.renderMarkdown(res.answer)}</div>
          </div>
          ${
            res.references.length
              ? `<div style="margin-top:12px;"><strong style="font-size:0.84rem;">Source Citations:</strong>` +
                res.references
                  .map(
                    (r) => `<div style="margin-top:6px;padding:8px;border-radius:6px;border:1px solid var(--border-subtle);font-size:0.8rem;color:var(--text-secondary);">
                    <strong>Page ${r.page_number || "?"}, Chunk ${r.chunk_index}:</strong> ${UI.escapeHtml(r.excerpt.slice(0, 220))}...
                  </div>`
                  )
                  .join("") +
                `</div>`
              : ""
          }
        `;
      } catch (err) {
        UI.toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Ask Document";
      }
    };
  }

  // ---------------- 7. PERSONAL AI MEMORY VIEW ----------------
  async function renderMemory() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <input id="memSearch" type="search" class="form-control" placeholder="Search memories..." />
          <select id="memCategoryFilter" class="form-control">
            <option value="">All Categories</option>
            <option value="preference">Preference</option>
            <option value="fact">Fact</option>
            <option value="goal">Goal</option>
            <option value="context">Context</option>
            <option value="workflow">Workflow</option>
          </select>
        </div>
        <button id="newMemoryBtn" class="btn btn-primary" type="button">+ Add Memory</button>
      </div>
      <div id="memoryList" class="item-list"></div>
    `;

    async function loadMemories() {
      const params = new URLSearchParams();
      const q = document.getElementById("memSearch").value.trim();
      const cat = document.getElementById("memCategoryFilter").value;
      if (q) {
        params.set("search", q);
        params.set("semantic", "true");
      }
      if (cat) params.set("category", cat);

      const items = await API.get(`/api/memory?${params.toString()}`);
      const list = document.getElementById("memoryList");
      if (!items.length) {
        list.innerHTML = UI.emptyState("No saved memories", "Add personal preferences or goals so AI LifeOS tailors responses to you.");
        return;
      }

      list.innerHTML = items
        .map(
          (m) => `
        <div class="list-row">
          <div class="list-row-main">
            <div class="list-row-title">${UI.escapeHtml(m.content)}</div>
            <div class="list-row-meta">
              <span class="badge badge-scheduled">${UI.escapeHtml(m.category)}</span>
              <span>Importance: ${m.importance}/10</span>
              <span>Source: ${UI.escapeHtml(m.source)}</span>
              <span>${m.is_active ? "Active" : "Paused"}</span>
            </div>
          </div>
          <div class="toolbar-group">
            <button class="btn btn-secondary btn-sm mem-toggle-btn" data-id="${m.id}" data-active="${m.is_active}">${m.is_active ? "Pause" : "Activate"}</button>
            <button class="btn btn-secondary btn-sm mem-edit-btn" data-id="${m.id}">Edit</button>
            <button class="btn btn-danger btn-sm mem-del-btn" data-id="${m.id}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      list.querySelectorAll(".mem-toggle-btn").forEach((b) => {
        b.onclick = async () => {
          const isActive = b.dataset.active === "true";
          await API.put(`/api/memory/${b.dataset.id}`, { is_active: !isActive });
          await loadMemories();
        };
      });
      list.querySelectorAll(".mem-edit-btn").forEach((b) => {
        b.onclick = () => {
          const item = items.find((x) => x.id === Number(b.dataset.id));
          openMemoryModal(loadMemories, item);
        };
      });
      list.querySelectorAll(".mem-del-btn").forEach((b) => {
        b.onclick = async () => {
          await API.del(`/api/memory/${b.dataset.id}`);
          UI.toast("Memory deleted", "info");
          await loadMemories();
        };
      });
    }

    document.getElementById("newMemoryBtn").onclick = () => openMemoryModal(loadMemories);
    document.getElementById("memSearch").oninput = loadMemories;
    document.getElementById("memCategoryFilter").onchange = loadMemories;
    await loadMemories();
  }

  function openMemoryModal(onSaved, existing = null) {
    UI.openModal(
      existing ? "Edit AI Memory" : "Add AI Memory",
      `
      <form id="memModalForm">
        <div class="form-group">
          <label>Memory Content</label>
          <textarea id="mMemContent" class="form-control" required>${existing ? UI.escapeHtml(existing.content) : ""}</textarea>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label>Category</label>
            <select id="mMemCategory" class="form-control">
              ${["preference", "fact", "goal", "context", "workflow", "general"]
                .map((c) => `<option value="${c}" ${existing && existing.category === c ? "selected" : ""}>${c}</option>`)
                .join("")}
            </select>
          </div>
          <div class="form-group">
            <label>Importance (1-10)</label>
            <input id="mMemImportance" type="number" min="1" max="10" class="form-control" value="${existing ? existing.importance : 7}" />
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:10px;">
          <button type="button" class="btn btn-secondary" onclick="UI.closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">${existing ? "Save Memory" : "Save"}</button>
        </div>
      </form>
    `
    );

    document.getElementById("memModalForm").onsubmit = async (e) => {
      e.preventDefault();
      const payload = {
        content: document.getElementById("mMemContent").value.trim(),
        category: document.getElementById("mMemCategory").value,
        importance: Number(document.getElementById("mMemImportance").value) || 5,
      };
      try {
        if (existing) {
          await API.put(`/api/memory/${existing.id}`, payload);
          UI.toast("Memory updated", "success");
        } else {
          await API.post("/api/memory", payload);
          UI.toast("Memory saved", "success");
        }
        UI.closeModal();
        await onSaved();
      } catch (err) {
        UI.toast(err.message, "error");
      }
    };
  }

  // ---------------- 8. SMART REMINDERS VIEW ----------------
  async function renderReminders() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <select id="remStatusFilter" class="form-control">
          <option value="">All Reminders</option>
          <option value="scheduled">Scheduled</option>
          <option value="triggered">Triggered</option>
          <option value="dismissed">Dismissed</option>
        </select>
        <button id="newReminderBtn" class="btn btn-primary" type="button">+ New Reminder</button>
      </div>
      <div id="remindersList" class="item-list"></div>
    `;

    async function loadReminders() {
      const s = document.getElementById("remStatusFilter").value;
      const items = await API.get(`/api/reminders${s ? `?status=${s}` : ""}`);
      const list = document.getElementById("remindersList");
      if (!items.length) {
        list.innerHTML = UI.emptyState("No reminders", "Create persistent reminders backed by APScheduler.");
        return;
      }

      list.innerHTML = items
        .map(
          (r) => `
        <div class="list-row">
          <div class="list-row-main">
            <div class="list-row-title">${UI.escapeHtml(r.title)}</div>
            ${r.message ? `<p style="margin:4px 0 6px;font-size:0.86rem;color:var(--text-secondary);">${UI.escapeHtml(r.message)}</p>` : ""}
            <div class="list-row-meta">
              <span class="badge badge-${r.status}">${r.status}</span>
              <span>Remind at: ${UI.formatDate(r.remind_at)}</span>
              ${r.triggered_at ? `<span>Triggered: ${UI.formatDate(r.triggered_at)}</span>` : ""}
            </div>
          </div>
          <div class="toolbar-group">
            ${
              r.status === "triggered" || r.status === "scheduled"
                ? `<button class="btn btn-secondary btn-sm rem-dismiss-btn" data-id="${r.id}">Dismiss</button>`
                : ""
            }
            <button class="btn btn-danger btn-sm rem-del-btn" data-id="${r.id}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      list.querySelectorAll(".rem-dismiss-btn").forEach((b) => {
        b.onclick = async () => {
          await API.put(`/api/reminders/${b.dataset.id}`, { status: "dismissed" });
          await refreshNavBadges();
          await loadReminders();
        };
      });
      list.querySelectorAll(".rem-del-btn").forEach((b) => {
        b.onclick = async () => {
          await API.del(`/api/reminders/${b.dataset.id}`);
          UI.toast("Reminder deleted", "info");
          await refreshNavBadges();
          await loadReminders();
        };
      });
    }

    document.getElementById("newReminderBtn").onclick = () => {
      const defaultTime = UI.toLocalInputValue(new Date(Date.now() + 30 * 60000).toISOString());
      UI.openModal(
        "Create Reminder",
        `
        <form id="remModalForm">
          <div class="form-group">
            <label>Title</label>
            <input id="mRemTitle" class="form-control" required />
          </div>
          <div class="form-group">
            <label>Message (optional)</label>
            <textarea id="mRemMsg" class="form-control"></textarea>
          </div>
          <div class="form-group">
            <label>Remind At</label>
            <input id="mRemTime" type="datetime-local" class="form-control" required value="${defaultTime}" />
          </div>
          <div style="display:flex;justify-content:flex-end;gap:10px;">
            <button type="button" class="btn btn-secondary" onclick="UI.closeModal()">Cancel</button>
            <button type="submit" class="btn btn-primary">Schedule Reminder</button>
          </div>
        </form>
      `
      );
      document.getElementById("remModalForm").onsubmit = async (e) => {
        e.preventDefault();
        try {
          await API.post("/api/reminders", {
            title: document.getElementById("mRemTitle").value.trim(),
            message: document.getElementById("mRemMsg").value.trim() || null,
            remind_at: new Date(document.getElementById("mRemTime").value).toISOString(),
          });
          UI.toast("Reminder scheduled", "success");
          UI.closeModal();
          await refreshNavBadges();
          await loadReminders();
        } catch (err) {
          UI.toast(err.message, "error");
        }
      };
    };

    document.getElementById("remStatusFilter").onchange = loadReminders;
    await loadReminders();
  }

  // ---------------- 9. ANALYTICS VIEW ----------------
  async function renderAnalytics() {
    contentArea.innerHTML = `
      <div class="toolbar">
        <select id="analyticsRange" class="form-control">
          <option value="7">Last 7 Days</option>
          <option value="14" selected>Last 14 Days</option>
          <option value="30">Last 30 Days</option>
        </select>
        <button id="askAiReportBtn" class="btn btn-primary" type="button">✦ Explain Report with AI</button>
      </div>
      <div id="analyticsStats" class="stats-grid"></div>
      <div class="grid-2">
        <div class="card">
          <h3 class="card-title" style="margin-bottom:14px;">Daily Completion &amp; Activity Trend</h3>
          <canvas id="analyticsTrendChart" height="220"></canvas>
        </div>
        <div class="card">
          <h3 class="card-title" style="margin-bottom:14px;">Tasks by Priority</h3>
          <canvas id="analyticsPriorityChart" height="220"></canvas>
        </div>
      </div>
    `;

    async function loadAnalytics() {
      const days = Number(document.getElementById("analyticsRange").value);
      const report = await API.get(`/api/analytics/productivity?days=${days}`);

      document.getElementById("analyticsStats").innerHTML = `
        <div class="stat-card"><div class="stat-label">Completed Today</div><div class="stat-value">${report.completed_today}</div></div>
        <div class="stat-card"><div class="stat-label">Completed This Week</div><div class="stat-value">${report.completed_this_week}</div></div>
        <div class="stat-card"><div class="stat-label">Completed This Month</div><div class="stat-value">${report.completed_this_month}</div></div>
        <div class="stat-card"><div class="stat-label">Events This Week</div><div class="stat-value">${report.events_this_week}</div></div>
      `;

      destroyCharts();
      renderTrendChart("analyticsTrendChart", report.daily_trends);
      renderPriorityChart("analyticsPriorityChart", report.tasks_by_priority);
    }

    document.getElementById("analyticsRange").onchange = loadAnalytics;
    document.getElementById("askAiReportBtn").onclick = async () => {
      await switchView("assistant");
      await sendChatMessage("Show and explain my weekly productivity report with actionable suggestions.");
    };

    await loadAnalytics();
  }

  function renderTrendChart(canvasId, dailyTrends) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    state.charts[canvasId] = new Chart(el.getContext("2d"), {
      type: "line",
      data: {
        labels: dailyTrends.map((d) => d.date.slice(5)),
        datasets: [
          {
            label: "Completed Tasks",
            data: dailyTrends.map((d) => d.completed),
            borderColor: "#10b981",
            backgroundColor: "rgba(16,185,129,0.15)",
            fill: true,
            tension: 0.35,
          },
          {
            label: "Created Tasks",
            data: dailyTrends.map((d) => d.created),
            borderColor: "#6366f1",
            tension: 0.35,
          },
          {
            label: "Events",
            data: dailyTrends.map((d) => d.events),
            borderColor: "#f59e0b",
            tension: 0.35,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: "#94a3b8" } } },
        scales: {
          x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.08)" } },
          y: { beginAtZero: true, ticks: { stepSize: 1, color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.08)" } },
        },
      },
    });
  }

  function renderPriorityChart(canvasId, byPriority) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    const labels = Object.keys(byPriority);
    const values = Object.values(byPriority);
    state.charts[canvasId] = new Chart(el.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: labels.length ? labels : ["None"],
        datasets: [
          {
            data: values.length ? values : [1],
            backgroundColor: ["#3b82f6", "#f59e0b", "#f97316", "#ef4444", "#64748b"],
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: "#94a3b8" } } },
      },
    });
  }

  // ---------------- 10. SETTINGS VIEW ----------------
  async function renderSettings() {
    const health = await API.get("/api/health", false);
    const currentTheme = document.documentElement.getAttribute("data-theme") || "dark";

    contentArea.innerHTML = `
      <div class="grid-2">
        <div class="card">
          <h3 class="card-title" style="margin-bottom:16px;">Profile &amp; Preferences</h3>
          <form id="settingsForm">
            <div class="form-group">
              <label>Username</label>
              <input class="form-control" value="${UI.escapeHtml(state.user.username)}" disabled />
            </div>
            <div class="form-group">
              <label>Email</label>
              <input class="form-control" value="${UI.escapeHtml(state.user.email)}" disabled />
            </div>
            <div class="form-group">
              <label>Full Name</label>
              <input id="setFullName" class="form-control" value="${state.user.full_name ? UI.escapeHtml(state.user.full_name) : ""}" />
            </div>
            <div class="form-group">
              <label>Interface Theme</label>
              <select id="setTheme" class="form-control">
                <option value="dark" ${currentTheme === "dark" ? "selected" : ""}>Dark Theme</option>
                <option value="light" ${currentTheme === "light" ? "selected" : ""}>Light Theme</option>
              </select>
            </div>
            <button type="submit" class="btn btn-primary">Save Settings</button>
          </form>
        </div>

        <div class="card">
          <h3 class="card-title" style="margin-bottom:16px;">System Status</h3>
          <div class="item-list">
            <div class="list-row">
              <div><strong>Backend API</strong><div class="list-row-meta">FastAPI + SQLAlchemy + JWT</div></div>
              <span class="badge badge-completed">${health.status}</span>
            </div>
            <div class="list-row">
              <div><strong>Google Gemini AI</strong><div class="list-row-meta">Official google-genai SDK</div></div>
              <span class="badge ${health.gemini_configured ? "badge-completed" : "badge-pending"}">
                ${health.gemini_configured ? "Configured" : "Not Configured"}
              </span>
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById("settingsForm").onsubmit = async (e) => {
      e.preventDefault();
      const theme = document.getElementById("setTheme").value;
      const updated = await API.put("/api/auth/me", {
        full_name: document.getElementById("setFullName").value.trim() || null,
        preferences: { theme },
      });
      state.user = updated;
      API.setSession(API.getToken(), updated);
      UI.applyTheme(theme);
      renderUserPill();
      UI.toast("Settings saved", "success");
    };
  }

  init();
})();
