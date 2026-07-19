const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

let assistantName = "Lumina";
let busy = false;

function escapeHtml(t) {
  return String(t).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail || res.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function showChat() {
  const has = $("#thread").children.length > 0;
  $("#empty").classList.toggle("hidden", has);
  $("#thread").classList.toggle("hidden", !has);
}

function addMessage(role, text) {
  const thread = $("#thread");
  const row = document.createElement("div");
  row.className = `msg ${role}`;
  if (role === "assistant") {
    row.innerHTML = `<div class="avatar spark"></div><div class="bubble">${escapeHtml(text)}</div>`;
  } else {
    row.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
  }
  thread.appendChild(row);
  showChat();
  thread.scrollTop = thread.scrollHeight;
  return row;
}

function addTyping() {
  const row = document.createElement("div");
  row.className = "msg assistant";
  row.id = "typing";
  row.innerHTML = `<div class="avatar spark"></div><div class="bubble typing">Думаю <span>.</span><span>.</span><span>.</span></div>`;
  $("#thread").appendChild(row);
  showChat();
  $("#thread").scrollTop = $("#thread").scrollHeight;
}

function removeTyping() {
  $("#typing")?.remove();
}

function setView(name) {
  $$(".view").forEach((v) => v.classList.remove("active"));
  $(`#view-${name}`).classList.add("active");
  $$(".icon-btn[data-view]").forEach((b) =>
    b.classList.toggle("active", b.dataset.view === name)
  );
  if (name === "memory") loadMemory();
  if (name === "profile") loadProfile();
  if (name === "settings") loadConfig();
}

async function refreshStatus() {
  const s = await api("/api/status");
  assistantName = s.assistant_name || "Lumina";
  $("#appName").textContent = assistantName;
  $("#input").placeholder = `Спроси ${assistantName}…`;
  const m = s.memory || {};
  if (s.mode === "gemini" || s.mode === "cloud") {
    $("#topMeta").textContent = s.has_key
      ? `облако · ${s.model} · память: ${m.facts || 0}`
      : "нужен ключ Gemini для телефона без ПК";
  } else if (s.mode === "local") {
    if (!s.ollama) {
      $("#topMeta").textContent = "ПК-режим: установи Ollama";
    } else if (!s.model_ready) {
      $("#topMeta").textContent = "Ollama есть — скачай модель";
    } else {
      $("#topMeta").textContent = `локально · ${s.model} · память: ${m.facts || 0}`;
    }
  } else {
    $("#topMeta").textContent = `память: ${m.facts || 0}`;
  }
  const hour = new Date().getHours();
  const hello = hour < 5 ? "Доброй ночи" : hour < 12 ? "Доброе утро" : hour < 18 ? "Привет" : "Добрый вечер";
  $("#greet").textContent = hello;
}

async function loadHistory() {
  const h = await api("/api/history?limit=100");
  $("#thread").innerHTML = "";
  for (const m of h.messages || []) {
    addMessage(m.role === "user" ? "user" : "assistant", m.content);
  }
  showChat();
}

async function sendText(text) {
  if (busy || !text.trim()) return;
  busy = true;
  $("#send").disabled = true;
  addMessage("user", text.trim());
  addTyping();
  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message: text.trim() }),
    });
    removeTyping();
    addMessage("assistant", data.reply);
    await refreshStatus();
  } catch (err) {
    removeTyping();
    addMessage("assistant", `Не получилось: ${err.message}`);
  } finally {
    busy = false;
    $("#send").disabled = false;
    $("#input").focus();
  }
}

$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("#input").value;
  $("#input").value = "";
  autosize();
  sendText(v);
});

$$(".chip[data-q]").forEach((c) => {
  c.addEventListener("click", () => {
    $("#input").value = c.dataset.q;
    $("#input").focus();
  });
});

$$(".icon-btn[data-view]").forEach((b) => {
  b.addEventListener("click", () => setView(b.dataset.view));
});

$("#btnNew").addEventListener("click", async () => {
  if (!confirm("Начать новый чат? Долгая память сохранится.")) return;
  await api("/api/clear?keep_memory=true", { method: "POST" });
  $("#thread").innerHTML = "";
  showChat();
  setView("chat");
  await refreshStatus();
});

function autosize() {
  const el = $("#input");
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 180) + "px";
}
$("#input").addEventListener("input", autosize);
$("#input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
});

async function loadMemory() {
  const m = await api("/api/memory");
  const facts = $("#factList");
  facts.innerHTML = "";
  for (const f of m.facts || []) {
    const li = document.createElement("li");
    li.innerHTML = `<em>${escapeHtml(f.category)}</em>${escapeHtml(f.content)}`;
    facts.appendChild(li);
  }
  const sums = $("#sumList");
  sums.innerHTML = "";
  for (const s of m.summaries || []) {
    const li = document.createElement("li");
    li.textContent = s;
    sums.appendChild(li);
  }
  const notes = $("#noteList");
  notes.innerHTML = "";
  for (const n of m.notes || []) {
    const li = document.createElement("li");
    li.innerHTML = `<em>${escapeHtml(n.title)}</em>${escapeHtml(n.content)}`;
    notes.appendChild(li);
  }
}

$("#addFact").addEventListener("click", async () => {
  const content = $("#factText").value.trim();
  if (!content) return;
  await api("/api/memory/fact", {
    method: "POST",
    body: JSON.stringify({ category: $("#factCat").value, content, importance: 8 }),
  });
  $("#factText").value = "";
  await loadMemory();
  await refreshStatus();
});

$("#addNote").addEventListener("click", async () => {
  const title = $("#noteTitle").value.trim();
  const content = $("#noteBody").value.trim();
  if (!title || !content) return;
  await api("/api/memory/note", {
    method: "POST",
    body: JSON.stringify({ title, content }),
  });
  $("#noteTitle").value = "";
  $("#noteBody").value = "";
  await loadMemory();
});

async function loadProfile() {
  const p = await api("/api/profile");
  $("#userName").value = p.user_name || "";
  $("#assistantName").value = p.assistant_name || "";
  $("#userProfile").value = p.user_profile || "";
  $("#customStyle").value = p.custom_style || "";
  $("#extra").value = p.extra_instructions || "";
}

$("#saveProfile").addEventListener("click", async () => {
  await api("/api/profile", {
    method: "POST",
    body: JSON.stringify({
      user_name: $("#userName").value,
      assistant_name: $("#assistantName").value,
      user_profile: $("#userProfile").value,
      custom_style: $("#customStyle").value,
      extra_instructions: $("#extra").value,
    }),
  });
  await refreshStatus();
  alert("Сохранено");
});

async function loadConfig() {
  const c = await api("/api/config");
  $("#apiBase").value = c.api_base || "";
  $("#apiKey").value = "";
  $("#apiKey").placeholder = c.api_key_set
    ? "ключ сохранён — введи новый, чтобы заменить"
    : "sk-or-…";
  $("#model").value = c.model || "";
  $("#temperature").value = c.temperature ?? 0.75;
  $("#maxTokens").value = c.max_tokens ?? 2048;
}

$("#saveConfig").addEventListener("click", async () => {
  const body = {
    api_base: $("#apiBase").value,
    model: $("#model").value,
    temperature: Number($("#temperature").value),
    max_tokens: Number($("#maxTokens").value),
    mode: ($("#apiBase").value || "").includes("11434") ? "local" : "cloud",
  };
  const key = $("#apiKey").value.trim();
  if (key) body.api_key = key;
  await api("/api/config", { method: "POST", body: JSON.stringify(body) });
  $("#configMsg").textContent = "Сохранено";
  await refreshStatus();
});

$("#btnLocal").addEventListener("click", async () => {
  $("#localMsg").textContent = "Включаю локальный режим…";
  try {
    const r = await api("/api/setup/local", { method: "POST" });
    $("#localMsg").textContent = r.ollama
      ? "Готово. Теперь нажми «Скачать модель»."
      : "Режим ПК включён. Сначала установи и запусти Ollama.";
    await loadConfig();
    await refreshStatus();
  } catch (e) {
    $("#localMsg").textContent = e.message;
  }
});

$("#btnPull").addEventListener("click", async () => {
  $("#localMsg").textContent = "Скачиваю модель (~2 ГБ) — подожди 2–10 минут…";
  $("#btnPull").disabled = true;
  try {
    const model = $("#model")?.value?.trim() || "llama3.2:3b";
    const r = await api("/api/pull", {
      method: "POST",
      body: JSON.stringify({ model }),
    });
    $("#localMsg").textContent = `Модель готова: ${r.model}. Можно писать в чат!`;
    await refreshStatus();
  } catch (e) {
    $("#localMsg").textContent = e.message;
  } finally {
    $("#btnPull").disabled = false;
  }
});

$("#btnGemini").addEventListener("click", async () => {
  const key = $("#geminiKey").value.trim();
  if (!key) {
    $("#geminiMsg").textContent = "Вставь ключ с aistudio.google.com/apikey";
    return;
  }
  $("#geminiMsg").textContent = "Проверяю ключ…";
  $("#btnGemini").disabled = true;
  try {
    const r = await api("/api/setup/gemini", {
      method: "POST",
      body: JSON.stringify({ api_key: key }),
    });
    $("#geminiMsg").textContent = r.ok
      ? "Облако включено. С телефона пока зайдёшь, только если ПК дома запущен — или задеплоим сайт."
      : `Ошибка: ${r.preview}`;
    $("#geminiKey").value = "";
    await loadConfig();
    await refreshStatus();
  } catch (e) {
    $("#geminiMsg").textContent = e.message;
  } finally {
    $("#btnGemini").disabled = false;
  }
});

(async () => {
  try {
    await refreshStatus();
    await loadHistory();
  } catch {
    $("#topMeta").textContent = "сервер не отвечает — запусти start.bat";
  }
})();
