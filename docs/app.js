const STORE = "lumina_v1";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const SYSTEM = `Ты — Lumina, умный ИИ-помощник в духе Gemini: полезный, живой, по делу.
Пиши на языке пользователя. Без канцелярита и лишних отказов.
На взрослые темы отвечай прямо (18+ вымысел ок).
Жёсткий запрет: сексуальный контент с несовершеннолетними.
Используй блок памяти о пользователе, если он есть.`;

function load() {
  try {
    return JSON.parse(localStorage.getItem(STORE) || "{}");
  } catch {
    return {};
  }
}

function save(data) {
  localStorage.setItem(STORE, JSON.stringify(data));
}

function state() {
  const s = load();
  return {
    apiKey: s.apiKey || "",
    userName: s.userName || "Пользователь",
    profile: s.profile || "",
    messages: s.messages || [],
    facts: s.facts || [],
  };
}

function patch(p) {
  save({ ...state(), ...p });
}

function escapeHtml(t) {
  return String(t).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function showChat() {
  const has = $("#thread").children.length > 0;
  $("#empty").classList.toggle("hidden", has);
  $("#thread").classList.toggle("hidden", !has);
}

function addBubble(role, text) {
  const row = document.createElement("div");
  row.className = `msg ${role}`;
  if (role === "assistant") {
    row.innerHTML = `<div class="avatar spark"></div><div class="bubble">${escapeHtml(text)}</div>`;
  } else {
    row.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
  }
  $("#thread").appendChild(row);
  showChat();
  $("#thread").scrollTop = $("#thread").scrollHeight;
}

function setView(name) {
  $$(".view").forEach((v) => v.classList.remove("active"));
  $(`#view-${name}`).classList.add("active");
  $$(".icon-btn[data-view]").forEach((b) =>
    b.classList.toggle("active", b.dataset.view === name)
  );
  if (name === "memory") renderFacts();
  if (name === "settings") {
    const s = state();
    $("#apiKey").value = s.apiKey;
    $("#userName").value = s.userName;
    $("#profile").value = s.profile;
  }
}

function refreshMeta() {
  const s = state();
  $("#topMeta").textContent = s.apiKey
    ? `облако · память: ${s.facts.length} · сообщений: ${s.messages.length}`
    : "нужен ключ Gemini в настройках";
  const hour = new Date().getHours();
  $("#greet").textContent =
    hour < 5 ? "Доброй ночи" : hour < 12 ? "Доброе утро" : hour < 18 ? "Привет" : "Добрый вечер";
}

function renderHistory() {
  $("#thread").innerHTML = "";
  for (const m of state().messages) {
    addBubble(m.role === "user" ? "user" : "assistant", m.content);
  }
  showChat();
}

function renderFacts() {
  const list = $("#factList");
  list.innerHTML = "";
  for (const f of state().facts) {
    const li = document.createElement("li");
    li.textContent = f;
    list.appendChild(li);
  }
}

function memoryBlock() {
  const s = state();
  const parts = [];
  if (s.userName) parts.push(`Имя пользователя: ${s.userName}`);
  if (s.profile) parts.push(`Профиль:\n${s.profile}`);
  if (s.facts.length) parts.push("Факты:\n" + s.facts.map((f) => `- ${f}`).join("\n"));
  return parts.join("\n\n");
}

function maybeRemember(userText) {
  // простые эвристики без второго запроса к API
  const facts = [...state().facts];
  const patterns = [
    /меня зовут\s+([А-Яа-яA-Za-zЁё\-]+)/i,
    /запомни[:\s]+(.+)/i,
    /я (живу|учусь|работаю|люблю|не люблю)\s+(.+)/i,
  ];
  for (const re of patterns) {
    const m = userText.match(re);
    if (m) {
      const fact = m[0].trim();
      if (fact.length > 3 && !facts.includes(fact)) facts.push(fact.slice(0, 200));
    }
  }
  if (facts.length !== state().facts.length) patch({ facts: facts.slice(-40) });
}

async function askGemini(userText) {
  const s = state();
  if (!s.apiKey) throw new Error("Сначала вставь ключ Gemini в ⚙ Настройки");

  const contents = [];
  for (const m of s.messages.slice(-30)) {
    contents.push({
      role: m.role === "assistant" ? "model" : "user",
      parts: [{ text: m.content }],
    });
  }
  contents.push({ role: "user", parts: [{ text: userText }] });

  const mem = memoryBlock();
  const systemInstruction = {
    parts: [{ text: SYSTEM + (mem ? `\n\n## Память\n${mem}` : "") }],
  };

  const url =
    `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=${encodeURIComponent(s.apiKey)}`;

  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      systemInstruction,
      contents,
      generationConfig: { temperature: 0.8, maxOutputTokens: 2048 },
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    const msg = data?.error?.message || JSON.stringify(data).slice(0, 300);
    throw new Error(msg);
  }
  const text = data?.candidates?.[0]?.content?.parts?.map((p) => p.text).join("") || "";
  if (!text) throw new Error("Пустой ответ модели");
  return text.trim();
}

let busy = false;

async function sendText(text) {
  text = text.trim();
  if (!text || busy) return;
  busy = true;
  $("#send").disabled = true;
  addBubble("user", text);
  maybeRemember(text);

  const typing = document.createElement("div");
  typing.className = "msg assistant";
  typing.id = "typing";
  typing.innerHTML = `<div class="avatar spark"></div><div class="bubble typing">Думаю <span>.</span><span>.</span><span>.</span></div>`;
  $("#thread").appendChild(typing);
  showChat();

  try {
    const reply = await askGemini(text);
    $("#typing")?.remove();
    addBubble("assistant", reply);
    const msgs = [
      ...state().messages,
      { role: "user", content: text },
      { role: "assistant", content: reply },
    ].slice(-80);
    patch({ messages: msgs });
    refreshMeta();
  } catch (e) {
    $("#typing")?.remove();
    addBubble("assistant", `Не получилось: ${e.message}`);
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

$("#input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
});

function autosize() {
  const el = $("#input");
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 180) + "px";
}
$("#input").addEventListener("input", autosize);

$$(".chip[data-q]").forEach((c) =>
  c.addEventListener("click", () => {
    $("#input").value = c.dataset.q;
    $("#input").focus();
  })
);

$$(".icon-btn[data-view]").forEach((b) =>
  b.addEventListener("click", () => setView(b.dataset.view))
);

$("#btnNew").addEventListener("click", () => {
  if (!confirm("Очистить чат? Память останется.")) return;
  patch({ messages: [] });
  $("#thread").innerHTML = "";
  showChat();
  setView("chat");
  refreshMeta();
});

$("#saveSettings").addEventListener("click", () => {
  patch({
    apiKey: $("#apiKey").value.trim(),
    userName: $("#userName").value.trim() || "Пользователь",
    profile: $("#profile").value.trim(),
  });
  $("#settingsMsg").textContent = "Сохранено на этом устройстве";
  refreshMeta();
});

$("#addFact").addEventListener("click", () => {
  const t = $("#factText").value.trim();
  if (!t) return;
  patch({ facts: [...state().facts, t].slice(-40) });
  $("#factText").value = "";
  renderFacts();
  refreshMeta();
});

$("#clearMem").addEventListener("click", () => {
  if (!confirm("Удалить все факты?")) return;
  patch({ facts: [] });
  renderFacts();
  refreshMeta();
});

renderHistory();
refreshMeta();
if (!state().apiKey) setView("settings");
