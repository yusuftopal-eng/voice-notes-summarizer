const $ = (id) => document.getElementById(id);
const state = { notes: [], current: null, query: "", checked: loadChecked() };
const STATUS = { queued: "Sırada", transcribing: "Yazıya dökülüyor", summarizing: "Özetleniyor", done: "Hazır", failed: "Hata" };
const DATE = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
const DAY = new Intl.DateTimeFormat("tr-TR", { weekday: "short", day: "numeric", month: "short" });

function loadChecked() {
  try { return JSON.parse(localStorage.getItem("sesnot-checked") || "{}"); } catch { return {}; }
}
function saveChecked() {
  try { localStorage.setItem("sesnot-checked", JSON.stringify(state.checked)); } catch { /* private mode */ }
}
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 2500);
}
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}
const clock = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
function due(iso) {
  if (!iso) return null;
  const hasTime = iso.includes("T");
  const d = new Date(hasTime ? iso : iso + "T00:00");
  if (Number.isNaN(d.getTime())) return iso;
  return DAY.format(d) + (hasTime ? " " + iso.slice(11, 16) : "");
}

async function api(path, options) {
  const r = await fetch(path, options);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.status === 204 ? null : r.json();
}

async function refresh() {
  const q = state.query ? `?q=${encodeURIComponent(state.query)}` : "";
  state.notes = await api(`/api/notes${q}`);
  renderList();
  if (state.current) {
    const fresh = state.notes.find((n) => n.id === state.current.id);
    if (fresh && (fresh.status !== state.current.status || !state.current.summary)) select(fresh.id, false);
  }
  const busy = state.notes.some((n) => !["done", "failed"].includes(n.status));
  clearTimeout(refresh.timer);
  if (busy) refresh.timer = setTimeout(refresh, 2000);
}

function renderList() {
  const ul = $("notes");
  ul.replaceChildren(
    ...state.notes.map((n) =>
      el("li", { "aria-current": String(state.current?.id === n.id), onclick: () => select(n.id) },
        el("div", { class: "title" }, n.summary?.title || n.filename),
        el("div", { class: "meta" }, el("span", {}, DATE.format(new Date(n.recorded_at))),
          el("span", { class: `pill ${n.status}` }, STATUS[n.status]))),
    ),
  );
  $("empty").hidden = state.notes.length > 0 || !!state.query;
}

async function select(id, scroll = true) {
  const n = await api(`/api/notes/${id}`);
  state.current = n;
  renderList();
  renderDetail(n);
  if (scroll && window.innerWidth < 760) $("detail").scrollIntoView({ behavior: "smooth" });
}

function renderDetail(n) {
  const s = n.summary;
  const audio = el("audio", { controls: "", preload: "metadata", src: `/api/notes/${n.id}/audio` });
  const meta = [DATE.format(new Date(n.recorded_at)), n.duration ? clock(n.duration) : null, s?.engine].filter(Boolean).join(" · ");
  const parts = [el("h1", {}, s?.title || n.filename), el("div", { class: "muted" }, meta), audio];

  if (n.status !== "done") {
    parts.push(el("div", { class: `status ${n.status}` }, n.status === "failed" ? `İşlenemedi: ${n.error}` : `${STATUS[n.status]}…`));
  }
  if (s) {
    parts.push(el("div", { class: "toolbar" },
      el("button", { onclick: () => copyMarkdown(n) }, "Markdown kopyala"),
      el("button", { onclick: () => downloadMarkdown(n) }, ".md indir"),
      el("button", { onclick: () => resummarize(n) }, "Yeniden özetle"),
      el("button", { onclick: () => remove(n) }, "Sil")));
    parts.push(el("h2", {}, "Özet"), el("ul", { class: "bullets" }, ...s.bullets.map((b) => el("li", {}, b))));
    if (s.action_items.length) {
      parts.push(el("h2", {}, `Yapılacaklar (${s.action_items.length})`),
        el("ul", { class: "tasks" }, ...s.action_items.map((a, i) => taskItem(n, a, i))));
    }
    if (s.decisions.length) parts.push(el("h2", {}, "Kararlar"), el("ul", { class: "bullets" }, ...s.decisions.map((d) => el("li", {}, d))));
    if (s.tags.length) parts.push(el("div", { class: "tags", style: "margin-top:16px" }, ...s.tags.map((t) => el("span", { class: "chip" }, "#" + t))));
  }
  if (n.segments.length) {
    parts.push(el("h2", {}, "Transkript"), el("div", { class: "transcript" }, ...n.segments.map((seg) =>
      el("p", { onclick: () => { audio.currentTime = seg.start; audio.play(); }, title: "Bu noktadan dinle" },
        el("time", {}, clock(seg.start)), el("span", {}, seg.text)))));
  }
  $("detail").replaceChildren(...parts);
}

function taskItem(n, a, i) {
  const key = `${n.id}:${i}:${a.task}`;
  const li = el("li", { class: state.checked[key] ? "checked" : "" });
  const box = el("input", { type: "checkbox", "aria-label": "Tamamlandı" });
  box.checked = !!state.checked[key];
  box.addEventListener("change", () => {
    state.checked[key] = box.checked;
    li.classList.toggle("checked", box.checked);
    saveChecked();
  });
  li.append(box, el("div", {}, el("div", { class: "task" }, a.task),
    el("div", { class: "chips" }, a.owner ? el("span", { class: "chip" }, a.owner) : null,
      a.due ? el("span", { class: "chip due", title: a.due_text || "" }, due(a.due)) : null)));
  return li;
}

async function copyMarkdown(n) {
  const md = await (await fetch(`/api/notes/${n.id}/markdown`)).text();
  await navigator.clipboard.writeText(md);
  toast("Markdown kopyalandı");
}
async function downloadMarkdown(n) {
  const md = await (await fetch(`/api/notes/${n.id}/markdown`)).text();
  const a = el("a", { href: URL.createObjectURL(new Blob([md], { type: "text/markdown" })), download: `not-${n.id}.md` });
  a.click();
  URL.revokeObjectURL(a.href);
}
async function resummarize(n) {
  toast("Yeniden özetleniyor…");
  renderDetail(await api(`/api/notes/${n.id}/resummarize`, { method: "POST" }));
  refresh();
}
async function remove(n) {
  if (!confirm("Bu not ve ses kaydı silinsin mi?")) return;
  await api(`/api/notes/${n.id}`, { method: "DELETE" });
  state.current = null;
  $("detail").replaceChildren(el("div", { class: "placeholder muted" }, "Not silindi."));
  refresh();
}

async function upload(file, recordedAt = new Date(file.lastModified || Date.now())) {
  const form = new FormData();
  form.append("file", file);
  const pad = (x) => String(x).padStart(2, "0");
  const d = recordedAt;
  form.append("recorded_at", `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`);
  try {
    const note = await api("/api/notes", { method: "POST", body: form });
    toast("Yüklendi, işleniyor…");
    await refresh();
    select(note.id);
  } catch (e) {
    toast(`Yüklenemedi: ${e.message}`);
  }
}

// Recording ---------------------------------------------------------------
let recorder = null;
let started = null;
let ticker = null;
$("record").addEventListener("click", async () => {
  if (recorder) return recorder.stop();
  if (!navigator.mediaDevices?.getUserMedia) return toast("Bu tarayıcı kayıt desteklemiyor");
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    return toast("Mikrofon izni verilmedi");
  }
  const type = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported(t)) || "";
  recorder = new MediaRecorder(stream, type ? { mimeType: type } : {});
  const chunks = [];
  started = new Date();
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = () => {
    stream.getTracks().forEach((t) => t.stop());
    clearInterval(ticker);
    $("record").classList.remove("recording");
    $("record-label").textContent = "Kaydet";
    const ext = recorder.mimeType.includes("mp4") ? "m4a" : recorder.mimeType.includes("ogg") ? "ogg" : "webm";
    const blob = new Blob(chunks, { type: recorder.mimeType });
    recorder = null;
    upload(new File([blob], `kayit-${started.toISOString().slice(0, 16).replace(":", "")}.${ext}`, { type: blob.type }), started);
  };
  recorder.start();
  $("record").classList.add("recording");
  ticker = setInterval(() => ($("record-label").textContent = `Durdur ${clock((Date.now() - started) / 1000)}`), 500);
  $("record-label").textContent = "Durdur 00:00";
});

$("file").addEventListener("change", (e) => {
  if (e.target.files[0]) upload(e.target.files[0]);
  e.target.value = "";
});
let dragDepth = 0;
window.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; $("drop").hidden = false; });
window.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("drop").hidden = true; } });
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => {
  e.preventDefault();
  dragDepth = 0;
  $("drop").hidden = true;
  const file = e.dataTransfer.files[0];
  if (file) upload(file);
});
let searchTimer;
$("search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.query = e.target.value.trim(); refresh(); }, 250);
});

refresh().then(() => { if (state.notes[0]) select(state.notes[0].id, false); });
