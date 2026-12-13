/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
const DEFAULT_UI = {
  sendKey: "enter",
  busySend: "steer",
  notifyDone: true,
  notifySound: false,
  autoScroll: true,
  showDuration: true,
  inboxEnabled: true,
  themeMode: "custom",
  font: "skin",
  chatWidth: "standard",
  toolsEnabled: false,
  autoApprove: false,
  fontSize: "md",
  collapsedProviders: [],
  sidebarOpen: true,
  reasoning: "none",
  lastModel: null,
  folderFilter: "all",
  botBubble: true
};

const TEXT_EXT = /\.(txt|md|markdown|py|js|jsx|ts|tsx|json|csv|tsv|html?|css|scss|xml|ya?ml|toml|ini|cfg|conf|log|sql|sh|bat|ps1|c|h|cpp|hpp|cs|java|kt|go|rs|rb|php|swift|dart|lua|r|vue|svelte|env|gitignore|ui|qss)$/i;
const MAX_FILE = 25 * 1024 * 1024;
const MAX_TEXT_FILE = 1024 * 1024;
const ATTACH_RE = /\n*\[TỆP: ([^\]\n]+)\]\n```[^\n]*\n[\s\S]*?\n```/g;
const MEDIA_RE = /\n*\[MEDIA:([^|\]\n]+)\|([^|\]\n]+)\|([^|\]\n]+)\|([^\]\n]+)\]/g;

const SUGGESTIONS = [
  { icon: <IconTerminal size={14} />, text: "Viết code Python PySide6 tạo cửa sổ có nút bấm" },
  { icon: <IconBrain size={14} />, text: "Giải thích cách QWebChannel kết nối Python với JavaScript" },
  { icon: <IconSparkles size={14} />, text: "Gợi ý 5 ý tưởng đồ án cuối khoá về AI" },
  { icon: <IconFile size={14} />, text: "Tóm tắt nội dung tệp mình gửi kèm" }
];

const EFFORTS = [
  { id: "none", label: "TẮT" },
  { id: "low", label: "THẤP" },
  { id: "medium", label: "VỪA" },
  { id: "high", label: "CAO" }
];

function modelHasEffort(id) {
  return /(^|[-_/.])(low|medium|high|minimal|max|thinking|reasoning|reasoner|think|nothink)([-_.]|$)/i.test(id || "");
}

function splitAttachments(content) {
  const source = content || "";
  const matches = [];
  const files = [];
  ATTACH_RE.lastIndex = 0;
  MEDIA_RE.lastIndex = 0;
  let match;
  while ((match = ATTACH_RE.exec(source))) {
    matches.push({ index: match.index, end: ATTACH_RE.lastIndex, file: {
      name: match[1], kind: "text", size: match[0].length, raw: match[0].replace(/^\n+/, "")
    } });
  }
  while ((match = MEDIA_RE.exec(source))) {
    const mime = match[2];
    matches.push({ index: match.index, end: MEDIA_RE.lastIndex, file: {
      name: match[1], mime, type: mime, size: Number(match[3]) || 0, data: match[4],
      kind: mime.startsWith("image/") ? "image" : mime.startsWith("video/") ? "video" : "file"
    } });
  }
  matches.sort((a, b) => a.index - b.index);
  matches.forEach((entry) => files.push(entry.file));
  let text = source;
  for (let i = matches.length - 1; i >= 0; i--) {
    text = text.slice(0, matches[i].index) + text.slice(matches[i].end);
  }
  text = text.trim();
  return { text, files };
}

function fileBlock(f) {
  if (f.raw) return f.raw;
  if (f.data) return `[MEDIA:${f.name}|${f.type || f.mime || "application/octet-stream"}|${f.size}|${f.data}]`;
  return `[TỆP: ${f.name}]\n` + "```" + `${(f.name.split(".").pop() || "").toLowerCase()}\n${f.text || ""}\n` + "```";
}
function composeContent(base, files) {
  let value = base || "";
  (files || []).forEach((f) => { value += (value ? "\n\n" : "") + fileBlock(f); });
  return value;
}
const VIDEO_EXT = /\.(mp4|m4v|mov|avi|mkv|webm|wmv|flv|mpe?g|3gp|3g2|ts|mts|m2ts|ogv|vob)$/i;
function isVideoFile(f) {
  return String(f.type || "").startsWith("video/") || VIDEO_EXT.test(f.name || "");
}
function readAttachment(f, done, onError) {
  const type = f.type || "";
  const isText = TEXT_EXT.test(f.name) || type.startsWith("text/");
  const asText = isText && f.size <= MAX_TEXT_FILE;
  const kind = type.startsWith("image/") ? "image" : type.startsWith("video/") ? "video" : "file";
  const previewUrl = kind === "image" ? URL.createObjectURL(f) : "";
  const r = new FileReader();
  r.onload = (e) => done(asText
    ? { name: f.name, size: f.size, type: type || "text/plain", text: String(e.target.result || ""), kind: "text" }
    : { name: f.name, size: f.size, type: type || "application/octet-stream", data: String(e.target.result || ""), previewUrl, kind });
  r.onerror = () => { if (previewUrl) URL.revokeObjectURL(previewUrl); onError && onError(); };
  if (asText) r.readAsText(f); else r.readAsDataURL(f);
}

function dataUrlToBlobUrl(dataUrl) {
  try {
    const comma = String(dataUrl || "").indexOf(",");
    if (comma < 0) return "";
    const head = dataUrl.slice(0, comma);
    const body = dataUrl.slice(comma + 1);
    const mime = (head.match(/^data:([^;]+)/) || [])[1] || "application/octet-stream";
    const raw = head.includes(";base64") ? atob(body) : decodeURIComponent(body);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
    return URL.createObjectURL(new Blob([bytes], { type: mime }));
  } catch (_) { return ""; }
}

function App() {
  const bridgeRef = useRef(null);
  const [connected, setConnected] = useState(false);
  const [startup, setStartup] = useState({ progress: 8, label: "Đang khởi tạo giao diện" });
  const startupReady = useRef({ settings: false, folders: false, conversations: false, conversation: false, models: false, backend: false });
  const startupDone = startupReady.current.settings && startupReady.current.folders && startupReady.current.conversations &&
    startupReady.current.conversation && startupReady.current.models && startupReady.current.backend;
  const markStartupReady = (part, progress, label) => {
    startupReady.current[part] = true;
    setStartup((current) => ({ progress: Math.max(current.progress, progress), label }));
  };
  useEffect(() => {
    const bar = document.querySelector("#nx-boot .nx-boot-track i");
    const label = document.querySelector("#nx-boot .nx-boot-card span");
    if (bar) bar.style.width = `${Math.max(8, startup.progress)}%`;
    if (label) label.textContent = `${startup.label} · ${startup.progress}%`;
  }, [startup]);
  useEffect(() => {
    const ready = startupReady.current;
    if (!ready.settings || !ready.folders || !ready.conversations || !ready.conversation || !ready.models || !ready.backend) return;
    setStartup((current) => current.progress >= 100 ? current : { progress: 100, label: "Sẵn sàng" });
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const splash = document.getElementById("nx-boot");
      if (splash) { splash.classList.add("done"); setTimeout(() => splash.remove(), 220); }
    }));
  }, [startup]);

  const [ui, setUiState] = useState(DEFAULT_UI);
  const uiLoadedRef = useRef(false);
  const uiSaveTimer = useRef(null);
  const setUi = (patch) => {
    setUiState((prev) => {
      const next = { ...prev, ...patch };
      if (uiLoadedRef.current) {
        clearTimeout(uiSaveTimer.current);
        uiSaveTimer.current = setTimeout(() => {
          bridgeRef.current && bridgeRef.current.saveUiSettings(JSON.stringify(next));
        }, 400);
      }
      return next;
    });
  };

  const [skinKey, setSkinKey] = useState("midnight");
  const [sysDark, setSysDark] = useState(window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)").matches : true);
  useEffect(() => {
    if (!window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const h = (e) => setSysDark(e.matches);
    mq.addEventListener ? mq.addEventListener("change", h) : mq.addListener(h);
    return () => (mq.removeEventListener ? mq.removeEventListener("change", h) : mq.removeListener(h));
  }, []);
  const effectiveSkin = ui.themeMode === "light" ? "daylight" : ui.themeMode === "dark" ? "midnight"
    : ui.themeMode === "system" ? (sysDark ? "midnight" : "daylight") : (SKINS[skinKey] ? skinKey : "midnight");
  useEffect(() => { applySkin(effectiveSkin, ui.font); }, [effectiveSkin]);
  useEffect(() => {
    const timer = setTimeout(() => applyFont(ui.font), 120);
    return () => clearTimeout(timer);
  }, [ui.font]);

  const [profile, setProfile] = useState({ user_avatar: "", sidebar_banner: "", bot_name: "Nexus AI", user_name: "", user_email: "", about_me: "" });
  const [conversations, setConversations] = useState([]);
  const [folders, setFolders] = useState([]);
  const [activeConvId, setActiveConvId] = useState("");
  const activeConvRef = useRef("");
  const [messages, setMessages] = useState([]);
  const [models, setModels] = useState([]);
  const [providers, setProviders] = useState([]);
  const [testStatus, setTestStatus] = useState({});
  const [dataInfo, setDataInfo] = useState({});
  const [params, setParamsState] = useState({ systemPrompt: "", temperature: 0.7, maxTokens: 4096, topP: 1, contextLimit: 20 });
  const setParams = (p) => setParamsState((prev) => ({ ...prev, ...p }));

  const [sel, setSel] = useState({ provider: "", model: "" });
  const selRef = useRef(sel);
  const modelsRef = useRef([]);
  const pickModel = (provider, model, persist = true) => {
    const s = { provider, model };
    selRef.current = s;
    setSel(s);
    if (persist) {
      setUi({ lastModel: s });
      bridgeRef.current && bridgeRef.current.selectModel(provider, model);
    }
  };

  const [generating, setGenerating] = useState({});
  const generatingRef = useRef({});
  const queueRef = useRef([]);
  const bgSendRef = useRef(new Set());
  const testTimers = useRef({});
  const streamBuf = useRef({});
  const optimisticRef = useRef({});
  const streamPaintPending = useRef(false);
  const [streamTick, setStreamTick] = useState(0);
  const [nowTick, setNowTick] = useState(Date.now());
  const liveTools = useRef({});
  const setGen = (convId, on) => {
    const next = { ...generatingRef.current };
    if (on) next[convId] = next[convId] || Date.now(); else delete next[convId];
    generatingRef.current = next;
    setGenerating(next);
  };

  const syncGenerating = (ids) => {
    const next = {};
    ids.forEach((id) => { next[id] = generatingRef.current[id] || Date.now(); });
    generatingRef.current = next;
    setGenerating(next);
  };

  const [inbox, setInbox] = useState(() => { try { return JSON.parse(localStorage.getItem("nx_inbox") || "[]"); } catch (e) { return []; } });
  const pushInbox = (kind, text, convId) => {
    if (!uiRef.current.inboxEnabled) return;
    setInbox((list) => {
      const next = [{ id: Date.now() + Math.random(), kind, text, convId: convId || "", at: new Date().toISOString(), unread: true }, ...list].slice(0, 500);
      try { localStorage.setItem("nx_inbox", JSON.stringify(next)); } catch (e) {}
      return next;
    });
  };
  const saveInbox = (upd) => setInbox((prev) => {
    const next = typeof upd === "function" ? upd(prev) : upd;
    try { localStorage.setItem("nx_inbox", JSON.stringify(next)); } catch (e) {}
    return next;
  });
  const revokeFiles = (list) => (list || []).forEach((x) => { if (x && x.previewUrl) URL.revokeObjectURL(x.previewUrl); });

  const [selecting, setSelecting] = useState(false);
  const [picked, setPicked] = useState([]);

  const [voice, setVoice] = useState({ state: "idle", level: 0 });
  const [schedules, setSchedules] = useState([]);
  const isGenActive = !!generating[activeConvId];
  const queueViewConvId = activeConvRef.current || activeConvId || (queueRef.current[0] && queueRef.current[0].convId) || "";
  useEffect(() => {
    if (!Object.keys(generating).length) return;
    const t = setInterval(() => setNowTick(Date.now()), 500);
    return () => clearInterval(t);
  }, [generating]);

  const [input, setInput] = useState("");
  const [files, setFiles] = useState([]);
  const [queueTick, setQueueTick] = useState(0);
  const [queueOpen, setQueueOpen] = useState(true);
  const [queueEditId, setQueueEditId] = useState("");
  const [queueEditText, setQueueEditText] = useState("");
  const [queueEditFiles, setQueueEditFiles] = useState([]);
  const [mediaPreview, setMediaPreview] = useState(null);
  const [mediaError, setMediaError] = useState("");
  const [dropping, setDropping] = useState(false);

  const closeMediaPreview = () => {
    if (mediaPreview && mediaPreview.blobUrl) URL.revokeObjectURL(mediaPreview.blobUrl);
    setMediaPreview(null);
    setMediaError("");
  };
  const openMediaPreview = (file) => {
    if (file.kind === "video") { playVideoFile(file); return; }
    const blobUrl = file.previewUrl ? "" : (file.data ? dataUrlToBlobUrl(file.data) : "");
    setMediaError("");
    setMediaPreview({ ...file, blobUrl, previewSrc: file.previewUrl || blobUrl || file.data || "" });
  };
  const [goalMode, setGoalMode] = useState(false);
  const [search, setSearch] = useState("");
  const [addingFolder, setAddingFolder] = useState(false);
  const [folderName, setFolderName] = useState("");
  const [dragConv, setDragConv] = useState(null);
  const [dropFolder, setDropFolder] = useState(null);
  const [menu, setMenu] = useState(null);
  const [editing, setEditing] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState("general");
  const [toasts, setToasts] = useState([]);
  const [dlg, setDlg] = useState(null);
  const [copied, setCopied] = useState("");
  const scrollRef = useRef(null);
  const taRef = useRef(null);
  const fileRef = useRef(null);
  const importRef = useRef(null);
  const nearBottom = useRef(true);
  const uiRef = useRef(ui);
  uiRef.current = ui;
  const profileRef = useRef(profile);
  profileRef.current = profile;

  // toast(kind, text, action, ms, convId) — text is uppercased unless action is { raw: true } (or action.raw is set).
  const toast = (kind, text, action, ms, convId) => {
    const raw = !!(action && action.raw);
    if (action && !action.run) action = null;
    text = raw ? String(text || "") : String(text || "").toUpperCase();
    pushInbox(kind, text, convId);
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t.slice(-3), { id, kind, text, action }]);
    setTimeout(() => dismissToast(id), ms || (action ? 7000 : kind === "error" ? 6000 : 3200));
  };
  const dismissToast = (id) => {
    setToasts((t) => t.map((x) => (x.id === id ? { ...x, leaving: true } : x)));
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 200);
  };
  const dlgSeq = useRef(0);
  const ask = (opts) => new Promise((resolve) => setDlg((prev) => {
    if (prev) prev.resolve(null);
    return { ...opts, resolve, key: ++dlgSeq.current };
  }));
  const closeDlg = (v) => { if (dlg) dlg.resolve(v); setDlg(null); };
  useEffect(() => {

    window.alert = (m) => { toast("info", String(m)); };
    window.open = (url) => { if (url && bridgeRef.current) bridgeRef.current.openExternal(String(url)); return null; };
  }, []);

  const beep = () => {
    try {
      const C = window.AudioContext || window.webkitAudioContext; const ctx = new C();
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "sine"; o.frequency.setValueAtTime(880, ctx.currentTime); o.frequency.exponentialRampToValueAtTime(1320, ctx.currentTime + 0.12);
      g.gain.setValueAtTime(0.0001, ctx.currentTime); g.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.3);
      o.connect(g); g.connect(ctx.destination); o.start(); o.stop(ctx.currentTime + 0.32);
      setTimeout(() => { try { ctx.close(); } catch (e) {} }, 500);
    } catch (e) {}
  };

  useEffect(() => {
    if (!(window.qt && window.qt.webChannelTransport && window.QWebChannel)) return;
    new QWebChannel(window.qt.webChannelTransport, (channel) => {
      const b = channel.objects.pyBridge;
      bridgeRef.current = b;
      window.pyBridge = b;
      setStartup({ progress: 22, label: "Đã kết nối ứng dụng" });

      b.uiSettingsLoaded.connect((json) => {
        let saved = {};
        try { saved = JSON.parse(json) || {}; } catch (e) {}
        const merged = { ...DEFAULT_UI, ...saved };
        setUiState(merged);
        uiLoadedRef.current = true;
        if (merged.lastModel) selRef.current = merged.lastModel;
        markStartupReady("settings", 38, "Đã tải cài đặt");
      });
      b.themeChanged.connect((name) => { setSkinKey(SKINS[name] ? name : "midnight"); });
      if (b.videoThumbReady) b.videoThumbReady.connect((key, url, dur) => videoStoreSet(key, url, dur));
      b.profileUpdated.connect((avatar, banner, botName, userName, email, about) =>
        setProfile({ user_avatar: avatar, sidebar_banner: banner, bot_name: botName || "Nexus AI", user_name: userName, user_email: email, about_me: about }));
      b.foldersUpdated.connect((json) => { try { setFolders(JSON.parse(json)); markStartupReady("folders", 48, "Đã tải thư mục"); } catch (e) {} });
      b.conversationsUpdated.connect((json, activeId) => {
        let convList = null;
        try { convList = JSON.parse(json); setConversations(convList); } catch (e) {}
        markStartupReady("conversations", 64, "Đã tải danh sách trò chuyện");
        const curId = activeConvRef.current;
        if (activeId && activeId === curId) bgSendRef.current.delete(activeId);
        if (activeId && activeId !== curId && bgSendRef.current.has(activeId)) {
          // Backend switched its active conversation because a queued message was sent in the background:
          // keep the user on the conversation they are viewing and restore it as active on the backend.
          bgSendRef.current.delete(activeId);
          if (curId && Array.isArray(convList) && convList.some((c) => c.id === curId)) { b.selectConversation(curId); return; }
        }
        if (activeId && activeId !== activeConvRef.current) {
          activeConvRef.current = activeId;
          setActiveConvId(activeId);
          b.selectConversation(activeId);
        }
      });
      b.conversationLoaded.connect((convJson, msgsJson) => {
        let conv = {}, msgs = [];
        try { conv = JSON.parse(convJson); msgs = JSON.parse(msgsJson); } catch (e) {}
        if (conv.id && conv.id !== activeConvRef.current) return;
        const pending = optimisticRef.current[conv.id] || [];
        const unmatched = pending.filter((temp) => !msgs.some((message) => message.role === "user" && message.content === temp.content));
        optimisticRef.current[conv.id] = unmatched;
        setMessages([...msgs, ...unmatched]);
        markStartupReady("conversation", 84, "Đã tải nội dung hội thoại");
        setEditing((e) => (e && msgs.some((x) => x.id === e.id) ? e : null));
        setParamsState({
          systemPrompt: conv.system_prompt || "", temperature: conv.temperature != null ? conv.temperature : 0.7,
          maxTokens: conv.max_tokens || 4096, topP: conv.top_p != null ? conv.top_p : 1, contextLimit: conv.context_limit || 20
        });
        if (!conv.generating && generatingRef.current[conv.id]) setGen(conv.id, false);
        if (conv.generating && !generatingRef.current[conv.id]) setGen(conv.id, true);
        if (conv.pending_tool) {
          const list = (liveTools.current[conv.id] || []).filter((x) => x.id !== conv.pending_tool.id);
          liveTools.current[conv.id] = [...list, conv.pending_tool];
        }
        const list = modelsRef.current;
        const cur = selRef.current;
        if (!msgs.length) {

          if (cur && cur.provider && cur.model && (conv.provider_id !== cur.provider || conv.model_id !== cur.model)) b.selectModel(cur.provider, cur.model);
        } else if (conv.provider_id && conv.model_id && list.some((m) => m.provider_id === conv.provider_id && m.id === conv.model_id)) {
          pickModel(conv.provider_id, conv.model_id, false);
        }
        nearBottom.current = true;
        setTimeout(() => scrollToBottom(false), 30);
      });
      b.modelsUpdated.connect((provsJson, modelsJson) => {
        let list = [];
        try { list = JSON.parse(modelsJson); } catch (e) {}
        modelsRef.current = list;
        setModels(list);
        const cur = selRef.current;
        if (cur && list.some((m) => m.provider_id === cur.provider && m.id === cur.model)) pickModel(cur.provider, cur.model, false);
        else if (list.length) pickModel(list[0].provider_id, list[0].id, false);
        else pickModel("", "", false);
        markStartupReady("models", 90, "Đã tải mô hình AI");
      });
      b.initialDataReady.connect(() => {
        startupReady.current.backend = true;
        setStartup((current) => current.progress < 96 ? { progress: 96, label: "Đang hoàn tất giao diện" } : current);
      });
      b.providersDataUpdated.connect((json) => { try { setProviders(JSON.parse(json)); } catch (e) {} });
      b.testResult.connect((pid, ok, msg) => {
        clearTimeout(testTimers.current[pid]);
        delete testTimers.current[pid];
        setTestStatus((s) => ({ ...s, [pid]: { loading: false, success: ok, message: msg } }));
        toast(ok ? "success" : "error", msg);
      });
      b.streamChunk.connect((convId, chunk) => {
        streamBuf.current[convId] = (streamBuf.current[convId] || "") + chunk;
        if (convId === activeConvRef.current && !streamPaintPending.current) {
          streamPaintPending.current = true;
          requestAnimationFrame(() => {
            streamPaintPending.current = false;
            setStreamTick((t) => t + 1);
          });
        }
      });
      b.toolEvent.connect((convId, json) => {
        let t; try { t = JSON.parse(json); } catch (e) { return; }
        const list = (liveTools.current[convId] || []).filter((x) => x.id !== t.id);

        if (t.phase === "pending" || t.phase === "running") list.push(t);
        else streamBuf.current[convId] = (streamBuf.current[convId] || "") + "\n\n" + TOOL_MARK + json + TOOL_MARK + "\n\n";
        liveTools.current[convId] = list;
        if (convId === activeConvRef.current && !streamPaintPending.current) {
          streamPaintPending.current = true;
          requestAnimationFrame(() => { streamPaintPending.current = false; setStreamTick((x) => x + 1); });
        }
        if (t.phase === "pending") {
          const c = (convsRef.current || []).find((x) => x.id === convId);
          if (convId !== activeConvRef.current) toast("info", "BOT CẦN BẠN DUYỆT LỆNH" + (c ? ": " + c.title : ""), { label: "MỞ", run: () => openConv(convId) }, 9000, convId);
        }
      });
      b.filesSelected.connect((raw) => {
        try {
          const selected = JSON.parse(raw || "[]");
          setFiles((prev) => [...prev, ...selected.filter((item) => item && item.path && item.size <= MAX_PATH_FILE)
            .filter((item) => !prev.some((x) => x.path === item.path))]);
        } catch (e) { toast("error", "KHÔNG ĐỌC ĐƯỢC DANH SÁCH TỆP"); }
      });
      b.generatingChanged.connect((json) => { try { syncGenerating(JSON.parse(json)); } catch (e) {} });
      b.schedulesUpdated.connect((json) => { try { setSchedules(JSON.parse(json)); } catch (e) {} });
      b.voiceState.connect((state, text) => {
        if (state === "level") { setVoice((v) => ({ ...v, level: Number(text) || 0 })); return; }
        if (state === "done") {
          setInput((cur) => (cur ? cur.replace(/\s*$/, " ") : "") + text);
          setVoice({ state: "idle", level: 0 });
          setTimeout(() => { const t = taRef.current; if (t) { t.focus(); t.style.height = "auto"; t.style.height = Math.min(220, t.scrollHeight) + "px"; } }, 30);
          return;
        }
        if (state === "error") { setVoice({ state: "idle", level: 0 }); toast("error", text); return; }
        setVoice({ state, level: 0 });
      });
      const endOf = (convId, kind, text) => {
        setGen(convId, false);
        delete streamBuf.current[convId];
        delete liveTools.current[convId];
        if (convId === activeConvRef.current) b.selectConversation(convId);
        const c = (convsRef.current || []).find((x) => x.id === convId);
        const away = convId !== activeConvRef.current || !document.hasFocus();
        if (kind === "done") {
          if (uiRef.current.notifyDone && away) toast("success", "BOT ĐÃ TRẢ LỜI XONG" + (c ? ": " + c.title : ""), convId !== activeConvRef.current ? { label: "MỞ", run: () => openConv(convId) } : null, 0, convId);
          else pushInbox("success", "BOT ĐÃ TRẢ LỜI XONG" + (c ? ": " + c.title : ""), convId);
        }
        if (kind === "error") {
          if (convId !== activeConvRef.current) toast("error", text, null, 0, convId); else pushInbox("error", text, convId);
        }
        setTimeout(() => flushQueueRef.current(convId), 120);
      };
      b.streamFinished.connect((convId) => endOf(convId, "done"));
      b.streamError.connect((convId, err) => endOf(convId, "error", err));
      b.streamStopped.connect((convId) => endOf(convId, "stopped"));
      b.exportResult.connect((fmt, path) => {
        if (!path) return;
        toast("success", (fmt === "backup" ? "ĐÃ SAO LƯU: " : "ĐÃ XUẤT FILE: ") + path, { label: "MỞ THƯ MỤC", run: () => b.openPath(path) });
      });
      b.notify.connect((kind, text) => toast(kind, text));

      setConnected(true);
      b.requestInitialData();
    });
  }, []);

  const convsRef = useRef([]);
  convsRef.current = conversations;

  const scrollToBottom = (smooth = true) => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  };
  useEffect(() => { if (ui.autoScroll && nearBottom.current) scrollToBottom(false); }, [streamTick, messages.length]);

  const openConv = (id) => {
    if (!id) return;
    activeConvRef.current = id;
    setActiveConvId(id);
    setMenu(null);
    bridgeRef.current && bridgeRef.current.selectConversation(id);
  };

  const newChat = () => {
    const f = ui.folderFilter;
    const b = bridgeRef.current;
    if (!b) return;
    if (f && f !== "all" && f !== "none") b.createNewChatInFolder(f); else b.createNewChat();
    setInput(""); setFiles([]);
    setTimeout(() => taRef.current && taRef.current.focus(), 50);
  };

  const fallbackCopy = useCallback((t, done) => {
    const ta = document.createElement("textarea"); ta.value = t; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); done(); } catch (e) {} ta.remove();
  }, []);
  const copyText = useCallback((t, label = "NỘI DUNG") => {
    const done = () => { setCopied(t); toast("success", `ĐÃ SAO CHÉP ${label}.`); setTimeout(() => setCopied(""), 1500); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(done, () => fallbackCopy(t, done));
    else fallbackCopy(t, done);
  }, []);
  const openLink = useCallback((url) => bridgeRef.current && bridgeRef.current.openExternal(url), []);

  const buildExtraPrompt = () => {
    const p = profileRef.current;
    const parts = [];
    if (p.bot_name) parts.push(`Tên của bạn là ${p.bot_name}.`);
    if (p.user_name) parts.push(`Người dùng tên là ${p.user_name}.`);
    if (p.about_me) parts.push(`Thông tin người dùng muốn bạn ghi nhớ:\n${p.about_me}`);
    return parts.join("\n");
  };

  const prepareRequest = (b, convId, model, goal) => {
    let extra = buildExtraPrompt();
    if (goal) extra += "\n\nCHẾ ĐỘ MỤC TIÊU: Người dùng giao một mục tiêu. Hãy lập kế hoạch ngắn, thực hiện lần lượt từng bước cho tới khi hoàn thành, rồi tóm tắt kết quả cuối cùng.";
    b.setRequestOptions(JSON.stringify({ tools: uiRef.current.toolsEnabled, auto_approve: uiRef.current.autoApprove,
      notify_device: uiRef.current.notifyDone, notify_sound: uiRef.current.notifySound,
      reasoning: modelHasEffort(model) ? "none" : uiRef.current.reasoning, extra_prompt: extra }));
    streamBuf.current[convId] = "";
    liveTools.current[convId] = [];
    setGen(convId, true);
  };

  const dispatchSend = (convId, text, provider, model, goal) => {
    const b = bridgeRef.current;
    if (!b) return;
    prepareRequest(b, convId, model, goal);
    // sendUserMessage makes convId the backend's active conversation; if the user is viewing another one, keep them there.
    if (convId && convId !== activeConvRef.current) bgSendRef.current.add(convId);
    b.sendUserMessage(text, provider, model, convId);
  };

  const sendQueuedItem = (item) => {
    if (item.convId === activeConvRef.current) {
      setMessages((list) => [...list, { id: "tmp_" + Date.now(), role: "user", content: item.text, created_at: new Date().toISOString(), pending: true }]);
    }
    dispatchSend(item.convId, item.text, item.provider, item.model, item.goal);
  };

  const flushQueue = (convId) => {
    const index = queueRef.current.findIndex((item) => item.convId === convId);
    if (index < 0 || generatingRef.current[convId]) return;
    const item = queueRef.current.splice(index, 1)[0];
    revokeFiles(item.files);
    if (queueEditId === item.id) { setQueueEditId(""); setQueueEditText(""); setQueueEditFiles([]); }
    setQueueTick((x) => x + 1);
    sendQueuedItem(item);
  };
  const flushQueueRef = useRef(null);
  flushQueueRef.current = flushQueue;
  const cancelQueued = (id) => {
    const item = queueRef.current.find((x) => x.id === id);
    if (item) revokeFiles(item.files);
    queueRef.current = queueRef.current.filter((x) => x.id !== id);
    if (queueEditId === id) { setQueueEditId(""); setQueueEditText(""); setQueueEditFiles([]); }
    setQueueTick((x) => x + 1);
    return item;
  };
  const editQueued = (item) => { setQueueEditId(item.id); setQueueEditText(item.rawText); setQueueEditFiles([...item.files]); };
  const saveQueued = (item) => {
    const value = queueEditText.trim();
    if (value || queueEditFiles.length) {
      item.rawText = value;
      item.files = [...queueEditFiles];
      item.text = item.compose(value, item.files);
    }
    setQueueEditId(""); setQueueEditText(""); setQueueEditFiles([]); setQueueTick((x) => x + 1);
  };
  const sendQueuedNow = (item) => {
    cancelQueued(item.id);
    if (generatingRef.current[item.convId]) {
      if (item.convId === activeConvRef.current) {
        setMessages((list) => [...list, { id: "steer_" + Date.now(), role: "user", content: item.text, created_at: new Date().toISOString(), followup: true }]);
      }
      bridgeRef.current && bridgeRef.current.steerMessage(item.convId, item.text, item.provider, item.model);
    } else sendQueuedItem(item);
  };

  const send = (overrideText) => {
    const raw = (overrideText != null ? overrideText : input).trim();
    if (!raw && !files.length) return;
    if (!connected) { toast("error", "CHƯA KẾT NỐI ĐƯỢC VỚI BACKEND PYTHON."); return; }
    if (!sel.provider || !sel.model) {
      toast("error", "CHƯA CÓ MODEL. HÃY THÊM API KEY VÀ KIỂM TRA KẾT NỐI.", { label: "MỞ CÀI ĐẶT", run: () => openSettings("providers") });
      return;
    }
    const queuedFiles = [...files];
    const composeText = (base, sourceFiles = queuedFiles) => composeContent(base, sourceFiles);
    let text = composeText(raw);
    // Always target the conversation the user is looking at (never steer into another running conversation).
    const convId = activeConvRef.current || activeConvId;
    const optimistic = { id: "tmp_" + Date.now(), role: "user", content: text, created_at: new Date().toISOString(), pending: true };
    const willQueue = !!generatingRef.current[convId] && uiRef.current.busySend === "queue";
    if (!willQueue) revokeFiles(queuedFiles);
    setInput(""); setFiles([]);
    if (taRef.current) taRef.current.style.height = "auto";
    nearBottom.current = true;
    if (generatingRef.current[convId]) {
      if (uiRef.current.busySend === "queue") {
        queueRef.current.push({ id: optimistic.id, convId, text, rawText: raw, files: queuedFiles, compose: composeText, provider: sel.provider, model: sel.model, goal: goalMode, tempId: optimistic.id });
        setQueueTick((x) => x + 1);
        toast("info", "ĐÃ XẾP HÀNG. TIN NHẮN SẼ ĐƯỢC GỬI SAU KHI BOT TRẢ LỜI XONG.");
      } else {
        const frozen = streamBuf.current[convId] || "";
        setMessages((list) => {
          const timeline = list.map((message) => message.followup ? { ...message, followup: false, pending: false } : message);
          if (frozen.trim()) timeline.push({ id: "live_" + Date.now(), role: "assistant", content: frozen, created_at: new Date().toISOString(), transient: true });
          timeline.push({ ...optimistic, followup: true });
          return timeline;
        });
        streamBuf.current[convId] = "";
        setStreamTick((tick) => tick + 1);
        bridgeRef.current && bridgeRef.current.steerMessage(convId, text, sel.provider, sel.model);
      }
    } else {
      optimisticRef.current[convId] = [...(optimisticRef.current[convId] || []), optimistic];
      setMessages((m) => [...m, optimistic]);
      dispatchSend(convId, text, sel.provider, sel.model, goalMode);
    }
    setTimeout(() => scrollToBottom(), 30);
  };

  const stop = () => {
    const cid = activeConvRef.current;
    bridgeRef.current && bridgeRef.current.stopGeneration(cid);
  };
  const approveTool = (t, ok) => {
    const cid = activeConvRef.current;
    liveTools.current[cid] = (liveTools.current[cid] || []).map((x) => (x.id === t.id ? { ...x, phase: ok ? "running" : "denied" } : x));
    setStreamTick((x) => x + 1);
    bridgeRef.current && bridgeRef.current.resolveToolApproval(cid, t.id, ok);
  };

  const toggleVoice = () => {
    const b = bridgeRef.current;
    if (!b) return;
    if (voice.state === "listening") b.stopVoice();
    else if (voice.state === "idle") { setVoice({ state: "listening", level: 0 }); b.startVoice(); }
  };

  const togglePick = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const exitSelect = () => { setSelecting(false); setPicked([]); };
  const deletePicked = async () => {
    if (!picked.length) return;
    const ok = await ask({ title: `XOÁ ${picked.length} HỘI THOẠI?`, message: "Các hội thoại đã chọn và toàn bộ tin nhắn bên trong sẽ bị xoá vĩnh viễn.", danger: true, okText: "XOÁ" });
    if (ok && bridgeRef.current) {
      queueRef.current = queueRef.current.filter((item) => { if (picked.includes(item.convId)) { revokeFiles(item.files); return false; } return true; });
      setQueueTick((x) => x + 1);
      bridgeRef.current.deleteConversations(JSON.stringify(picked)); exitSelect();
    }
  };
  const movePicked = (folderId) => {
    setMenu(null);
    if (picked.length && bridgeRef.current) { bridgeRef.current.moveConversations(JSON.stringify(picked), folderId); exitSelect(); }
  };

  const openSettings = (tab) => { setSettingsTab(tab || "general"); setSettingsOpen(true); setMenu(null); };

  const refreshDataInfo = () => {
    const b = bridgeRef.current;
    if (b && b.getDataInfo) b.getDataInfo((res) => { try { setDataInfo(JSON.parse(res)); } catch (e) {} });
  };

  const saveProfile = (patch, msg) => {
    const p = { ...profileRef.current, ...patch };
    setProfile(p);
    bridgeRef.current && bridgeRef.current.saveUserProfile(p.user_avatar || "", p.sidebar_banner || "", p.bot_name || "Nexus AI", p.user_name || "", p.user_email || "", p.about_me || "");
    if (msg) toast("success", msg);
  };

  const saveParams = () => {
    const b = bridgeRef.current;
    if (!b) return;
    const num = (v, d) => { const n = Number(v); return Number.isFinite(n) ? n : d; };
    b.saveConversationSettings(activeConvRef.current, params.systemPrompt || "", num(params.temperature, 0.7), Math.round(num(params.maxTokens, 4096)),
      num(params.topP, 1), Math.round(num(params.contextLimit, 20)));
  };

  // Wraps setTestStatus (used by SettingsModal): when a provider test starts (loading: true), arm a 30s watchdog
  // that clears the spinner if no testResult signal ever arrives.
  const setTestStatusTracked = (upd) => setTestStatus((prev) => {
    const next = typeof upd === "function" ? upd(prev) : upd;
    Object.keys(next || {}).forEach((pid) => {
      if (next[pid] && next[pid].loading && !(prev[pid] && prev[pid].loading)) {
        clearTimeout(testTimers.current[pid]);
        testTimers.current[pid] = setTimeout(() => {
          delete testTimers.current[pid];
          setTestStatus((s) => (s[pid] && s[pid].loading ? { ...s, [pid]: { loading: false, success: false, message: "Hết thời gian chờ kiểm tra kết nối (30 giây)." } } : s));
          toast("error", "HẾT THỜI GIAN CHỜ KIỂM TRA KẾT NỐI.");
        }, 30000);
      }
    });
    return next;
  });
  useEffect(() => () => Object.values(testTimers.current).forEach(clearTimeout), []);

  const onTheme = (k) => {
    setSkinKey(k);
    setUi({ themeMode: "custom" });
    bridgeRef.current && bridgeRef.current.changeTheme(k);
  };

  const applyFileList = (target, fn) => {
    if (target === "queue" || target === true) setQueueEditFiles(fn);
    else if (target === "edit") setEditing((e) => (e ? { ...e, files: fn(e.files || []) } : e));
    else setFiles(fn);
  };
  const addFiles = (list, target) => {
    Array.from(list || []).forEach((f) => {
      if (isVideoFile(f)) { toast("error", `KHÔNG HỖ TRỢ GỬI VIDEO: ${f.name}`); return; }
      if (f.size > MAX_FILE) { toast("error", `TỆP QUÁ LỚN (TỐI ĐA 25 MB): ${f.name}`); return; }
      readAttachment(f, (item) => {
        applyFileList(target, (prev) => {
          if (prev.some((x) => x.name === item.name && x.size === item.size)) { if (item.previewUrl) URL.revokeObjectURL(item.previewUrl); return prev; }
          return [...prev, item];
        });
      }, () => toast("error", `KHÔNG ĐỌC ĐƯỢC TỆP: ${f.name}`));
    });
  };
  const replaceFile = (target, index, list) => {
    const f = list && list[0];
    if (!f) return;
    if (isVideoFile(f)) { toast("error", `KHÔNG HỖ TRỢ GỬI VIDEO: ${f.name}`); return; }
    if (f.size > MAX_FILE) { toast("error", `TỆP QUÁ LỚN (TỐI ĐA 25 MB): ${f.name}`); return; }
    readAttachment(f, (item) => {
      applyFileList(target, (prev) => prev.map((x, i) => {
        if (i !== index) return x;
        if (x.previewUrl) URL.revokeObjectURL(x.previewUrl);
        return item;
      }));
    }, () => toast("error", `KHÔNG ĐỌC ĐƯỢC TỆP: ${f.name}`));
  };
  const removeFile = (target, index) => applyFileList(target, (prev) => {
    const x = prev[index];
    if (x && x.previewUrl) URL.revokeObjectURL(x.previewUrl);
    return prev.filter((_, i) => i !== index);
  });
  const importJson = (f) => {
    if (!f) return;
    if (!/\.json$/i.test(f.name || "") && f.type !== "application/json") { toast("error", "CHỈ HỖ TRỢ TỆP .JSON."); return; }
    if (f.size > 20 * 1024 * 1024) { toast("error", "TỆP QUÁ LỚN (TỐI ĐA 20 MB)."); return; }
    const r = new FileReader();
    r.onload = (e) => bridgeRef.current && bridgeRef.current.importConversationJson(String(e.target.result || ""));
    r.onerror = () => toast("error", "KHÔNG ĐỌC ĐƯỢC TỆP.");
    r.readAsText(f);
  };

  const renameConv = async (c) => {
    setMenu(null);
    const name = await ask({ title: "ĐỔI TÊN HỘI THOẠI", input: true, defaultValue: c.title, okText: "LƯU" });
    if (name && bridgeRef.current) bridgeRef.current.renameConversation(c.id, name);
  };
  const deleteConv = async (c) => {
    setMenu(null);
    const ok = await ask({ title: "XOÁ HỘI THOẠI?", message: `"${c.title}" và toàn bộ tin nhắn bên trong sẽ bị xoá vĩnh viễn.`, danger: true, okText: "XOÁ" });
    if (ok && bridgeRef.current) {
      queueRef.current = queueRef.current.filter((item) => { if (item.convId === c.id) { revokeFiles(item.files); return false; } return true; });
      setQueueTick((x) => x + 1);
      bridgeRef.current.deleteConversation(c.id);
    }
  };
  const exportConv = (c, fmt) => { setMenu(null); bridgeRef.current && bridgeRef.current.exportConversation(c.id, fmt); };
  const moveConv = (c, folderId) => { setMenu(null); bridgeRef.current && bridgeRef.current.setConversationFolder(c.id, folderId); };
  const pinConv = (c) => { setMenu(null); bridgeRef.current && bridgeRef.current.togglePinConversation(c.id); };

  const folderDoneRef = useRef(false);
  const startAddFolder = () => { folderDoneRef.current = false; setAddingFolder(true); };
  const createFolder = () => {
    if (folderDoneRef.current) return; // Enter/Escape already handled; ignore the blur fired on unmount
    folderDoneRef.current = true;
    const n = folderName.trim();
    if (n && bridgeRef.current) bridgeRef.current.createFolder(n);
    setFolderName(""); setAddingFolder(false);
  };
  const cancelFolder = () => { folderDoneRef.current = true; setAddingFolder(false); setFolderName(""); };
  const renameFolder = async (f) => {
    setMenu(null);
    const name = await ask({ title: "ĐỔI TÊN THƯ MỤC", input: true, defaultValue: f.name, okText: "LƯU" });
    if (name && bridgeRef.current) bridgeRef.current.renameFolder(f.id, name);
  };
  const deleteFolder = async (f) => {
    setMenu(null);
    const ok = await ask({ title: `XOÁ THƯ MỤC "${f.name}"?`, message: "Các hội thoại bên trong sẽ chuyển về CHƯA GÁN, không bị xoá.", danger: true, okText: "XOÁ" });
    if (ok && bridgeRef.current) {
      bridgeRef.current.deleteFolder(f.id);
      if (ui.folderFilter === f.id) setUi({ folderFilter: "all" });
    }
  };

  const deleteMsg = async (m) => {
    const ok = await ask({ title: "XOÁ TIN NHẮN NÀY?", danger: true, okText: "XOÁ" });
    if (ok && bridgeRef.current) {
      setMessages((list) => list.filter((x) => x.id !== m.id));
      bridgeRef.current.deleteMessage(m.id);
    }
  };
  const startEdit = (m) => {
    const { text, files: fl } = splitAttachments(m.content);
    setEditing({ id: m.id, text, files: fl });
  };
  const saveEdit = () => {
    if (!editing || (!editing.text.trim() && !(editing.files || []).length)) return;
    const convId = activeConvRef.current;
    const b = bridgeRef.current;
    if (!b || generatingRef.current[convId]) return;
    prepareRequest(b, convId, selRef.current.model, false);
    b.editAndResend(convId, editing.id, composeContent(editing.text.trim(), editing.files));
    setEditing(null);
  };
  const regenerate = () => {
    const convId = activeConvRef.current;
    const b = bridgeRef.current;
    if (!b || generatingRef.current[convId]) return;
    setMessages((list) => (list.length && list[list.length - 1].role === "assistant" ? list.slice(0, -1) : list));
    prepareRequest(b, convId, selRef.current.model, false);
    b.regenerateLast(convId);
  };

  useEffect(() => {
    const key = (e) => {
      if (dlg || settingsOpen) return;
      if (e.key === "Escape" && mediaPreview) { closeMediaPreview(); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "n") { e.preventDefault(); newChat(); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); const s = document.getElementById("nx-search"); s && s.focus(); }
      else if ((e.ctrlKey || e.metaKey) && e.key === ",") { e.preventDefault(); openSettings("general"); }
      else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") { e.preventDefault(); setUi({ sidebarOpen: !uiRef.current.sidebarOpen }); }
      else if (e.key === "Escape" && generatingRef.current[activeConvRef.current] && !menu) { stop(); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });

  const f = ui.folderFilter;
  const folderIds = new Set(folders.map((x) => x.id));
  const q = search.trim().toLowerCase();
  const visibleConvs = conversations.filter((c) => {
    const fid = folderIds.has(c.folder_id) ? c.folder_id : "";
    if (f !== "all" && fid !== f) return false;
    return !q || (c.title || "").toLowerCase().includes(q) || (c.last_message || "").toLowerCase().includes(q);
  });
  const pinned = visibleConvs.filter((c) => c.is_pinned);
  const recent = visibleConvs.filter((c) => !c.is_pinned);
  const countIn = (fid) => conversations.filter((c) => (fid === "none" ? !folderIds.has(c.folder_id) : c.folder_id === fid)).length;
  const curModel = models.find((m) => m.provider_id === sel.provider && m.id === sel.model);
  const activeConv = conversations.find((c) => c.id === activeConvId);
  const liveText = streamBuf.current[activeConvId] || "";
  const genStart = generating[activeConvId];
  const elapsed = genStart ? Math.max(0, (nowTick - genStart) / 1000) : 0;
  const lastBotIdx = (() => { for (let i = messages.length - 1; i >= 0; i--) if (messages[i].role === "assistant") return i; return -1; })();
  const msgSize = { sm: 14, md: 15, lg: 17 }[ui.fontSize] || 15;
  const canSend = (input.trim() || files.length) && connected;

  const unread = inbox.filter((n) => n.unread).length;
  const liveToolsHere = liveTools.current[activeConvId] || [];

  const ConvRow = (c, i) => {
    const gen = !!generating[c.id];
    const isPicked = picked.includes(c.id);
    return (
      <div key={c.id} className={"conv" + (!selecting && c.id === activeConvId ? " active" : "") + (dragConv === c.id ? " dragging" : "") + (isPicked ? " picked" : "")}
        style={{ animationDelay: Math.min(i, 12) * 18 + "ms" }}
        draggable={!selecting} onDragStart={(e) => { setDragConv(c.id); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.id); }}
        onDragEnd={() => { setDragConv(null); setDropFolder(null); }}
        onClick={() => (selecting ? togglePick(c.id) : openConv(c.id))}
        onContextMenu={(e) => { e.preventDefault(); if (!selecting) setMenu({ type: "conv", x: e.clientX, y: e.clientY, data: c }); }}>
        {selecting ? <span className={"tick" + (isPicked ? " on" : "")}>{isPicked && <IconCheck size={12} strokeWidth={3} />}</span>
          : <div className="conv-icon"><IconPlane size={14} /></div>}
        <div className="conv-body">
          <div className="conv-row">
            {c.is_pinned ? <IconPin size={12} className="pin" /> : null}
            <span className="conv-title" title={c.title}>{c.title}</span>
            {gen ? <span className="live" title="Đang trả lời" /> : <span className="conv-time">{fmtWhen(c.updated_at)}</span>}
          </div>
          <div className="conv-preview">{c.last_message}</div>
        </div>
        {!selecting && <button className="icon-btn sm conv-more" aria-label="Tuỳ chọn" onClick={(e) => {
          e.stopPropagation();
          const r = e.currentTarget.getBoundingClientRect();
          setMenu({ type: "conv", x: r.right - 4, y: r.bottom + 4, data: c });
        }}><IconMore size={15} /></button>}
      </div>
    );
  };

  const FolderChip = (id, label, count, folder) => (
    <button key={id} className={"chip" + (dropFolder === id ? " drop" : "")} aria-pressed={f === id ? "true" : "false"}
      onClick={() => setUi({ folderFilter: id })}
      onContextMenu={(e) => { if (!folder) return; e.preventDefault(); setMenu({ type: "folder", x: e.clientX, y: e.clientY, data: folder }); }}
      onDragOver={(e) => { if (dragConv && id !== "all") { e.preventDefault(); setDropFolder(id); } }}
      onDragLeave={() => setDropFolder(null)}
      onDrop={(e) => {
        e.preventDefault();
        const cid = dragConv || e.dataTransfer.getData("text/plain");
        if (cid && id !== "all" && bridgeRef.current) bridgeRef.current.setConversationFolder(cid, id === "none" ? "" : id);
        setDragConv(null); setDropFolder(null);
      }}
      title={folder ? "Chuột phải để đổi tên / xoá" : undefined}>
      {folder && <IconFolder size={12} />}
      <span>{label}</span>
      <span className="count">{count}</span>
    </button>
  );

  const Message = (m) => {
    // Lists are rendered from filtered arrays; use the index in the full `messages` array.
    const idx = messages.indexOf(m);
    const isTemp = m.pending || m.transient || /^(tmp|steer|live)_/.test(String(m.id || ""));
    const isUser = m.role === "user";
    const isLast = idx === messages.length - 1;
    if (editing && editing.id === m.id) {
      return (
        <div key={m.id} className="row user">
          <div className="edit-box">
            <textarea className="field" rows={Math.min(10, Math.max(2, editing.text.split("\n").length + 1))} autoFocus value={editing.text}
              onChange={(e) => setEditing({ ...editing, text: e.target.value })}
              onKeyDown={(e) => { if (e.nativeEvent.isComposing) return; if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveEdit(); } if (e.key === "Escape") { e.stopPropagation(); setEditing(null); } }} />
            <AttachmentEditor files={editing.files || []} onOpen={openMediaPreview}
              onRemove={(fl, i) => removeFile("edit", i)} onAdd={(list) => addFiles(list, "edit")} onReplace={(fl, i, list) => replaceFile("edit", i, list)} />
            <div className="row-flex" style={{ justifyContent: "flex-end" }}>
              <button className="btn btn-sm" onClick={() => setEditing(null)}>HUỶ</button>
              <button className="btn btn-sm btn-primary" disabled={(!editing.text.trim() && !(editing.files || []).length) || isGenActive} onClick={saveEdit}><IconSend size={12} />GỬI LẠI</button>
            </div>
          </div>
        </div>
      );
    }
    if (isUser) {
      const { text, files: fl } = splitAttachments(m.content);
      return (
        <div key={m.id} className={"row user" + (isLast ? " last" : "")}>
          <div className="bubble user bg-bubble-user user-bubble-colored" style={{ fontSize: msgSize, opacity: m.queued ? 0.6 : 1 }}>
            {fl.length > 0 && <MsgAttachments files={fl} onOpen={openMediaPreview} />}
            {text}
          </div>
          <div className="meta">
            <div className="act">
              <button className="icon-btn sm" title="Sao chép" onClick={() => copyText(text || m.content)}>{copied === (text || m.content) ? <IconCheck size={13} /> : <IconCopy size={13} />}</button>
              {!isTemp && <button className="icon-btn sm" title="Sửa & gửi lại" aria-label="Sửa & gửi lại" disabled={isGenActive} onClick={() => startEdit(m)}><IconEdit size={13} /></button>}
              {!isTemp && <button className="icon-btn sm" title="Xoá" aria-label="Xoá tin nhắn" onClick={() => deleteMsg(m)}><IconTrash size={13} /></button>}
            </div>
            <span>{m.queued ? "ĐANG XẾP HÀNG" : fmtTime(m.created_at)}</span>
          </div>
        </div>
      );
    }
    const isLastBot = idx === lastBotIdx;
    return (
      <div key={m.id} className={"row bot" + (isLast ? " last" : "")}>
        {m.is_error ? (
          <div className="bubble err">
            <div className="err-title"><IconAlert size={14} />KHÔNG NHẬN ĐƯỢC PHẢN HỒI</div>
            <div className="err-body">{m.content}</div>
            <div className="row-flex" style={{ marginTop: 10 }}>
              {isLastBot && <button className="btn btn-sm" disabled={isGenActive} onClick={regenerate}><IconRefresh size={12} />THỬ LẠI</button>}
              <button className="btn btn-sm" onClick={() => openSettings("providers")}><IconServer size={12} />NHÀ CUNG CẤP</button>
            </div>
          </div>
        ) : (
          <div className={"bubble bot bg-card" + (isFormatted(m.content) ? " formatted" : "")} style={{ fontSize: msgSize }}>
            <RichContent text={m.content} onLink={openLink} onCopy={copyText} copied="" />
          </div>
        )}
        <div className="meta">
          <span>{fmtTime(m.created_at)}</span>
          {ui.showDuration && m.duration > 0 && <span className="tag"><IconBolt size={11} />{fmtDuration(m.duration)}</span>}
          {m.model_used && <span className="tag" title={m.provider_used}>{m.model_used}</span>}
          <div className="act">
            {!m.is_error && <button className="icon-btn sm" title="Sao chép" aria-label="Sao chép" onClick={() => copyText(m.content)}>{copied === m.content ? <IconCheck size={13} /> : <IconCopy size={13} />}</button>}
            {isLastBot && !m.is_error && !isTemp && <button className="icon-btn sm" title="Tạo lại câu trả lời" aria-label="Tạo lại câu trả lời" disabled={isGenActive} onClick={regenerate}><IconRefresh size={13} /></button>}
            {!isTemp && <button className="icon-btn sm" title="Xoá" aria-label="Xoá tin nhắn" onClick={() => deleteMsg(m)}><IconTrash size={13} /></button>}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className={"nx-app" + (dropping ? " app-dropping" : "") + (settingsOpen ? " settings-open" : "") + (ui.botBubble ? " bot-bubble-on" : " bot-bubble-off")}
      onDragOver={(e) => { if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")) { e.preventDefault(); setDropping(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDropping(false); }}
      onDrop={(e) => { if (e.dataTransfer && e.dataTransfer.files.length) { e.preventDefault(); addFiles(e.dataTransfer.files); } setDropping(false); }}
      onContextMenu={(e) => { if (!e.target.closest("input,textarea,.md,.bubble")) e.preventDefault(); }}>
      {}
      {ui.sidebarOpen && (
        <aside className="nx-sidebar anim-slide">
          {profile.sidebar_banner && <div className="nx-banner" style={{ backgroundImage: `url(${profile.sidebar_banner})` }} />}
          <div className="sb-top">
            <div className="search">
              <IconSearch size={14} />
              <input id="nx-search" placeholder="Tìm kiếm" value={search} onChange={(e) => setSearch(e.target.value)}
                aria-label="Tìm kiếm hội thoại"
                onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setSearch(""); } }} />
              {search && <button className="icon-btn sm" style={{ width: 20, height: 20 }} onClick={() => setSearch("")} aria-label="Xoá tìm kiếm"><IconX size={12} /></button>}
            </div>
            <button className="new-chat" title="Cuộc trò chuyện mới (Ctrl+N)" aria-label="Cuộc trò chuyện mới" onClick={newChat}><IconPlus size={16} /></button>
          </div>

          {selecting ? (
            <div className="sel-bar">
              <span className="sel-count">ĐÃ CHỌN {picked.length}</span>
              <button className="btn btn-sm" onClick={() => setPicked(picked.length === visibleConvs.length ? [] : visibleConvs.map((c) => c.id))}>
                <IconCheckSquare size={13} />{picked.length === visibleConvs.length && visibleConvs.length ? "BỎ CHỌN TẤT CẢ" : "CHỌN TẤT CẢ"}
              </button>
              <button className="btn btn-sm" disabled={!picked.length} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ type: "move", x: r.left, y: r.bottom + 4 }); }}>
                <IconMove size={13} />CHUYỂN
              </button>
              <button className="btn btn-sm btn-danger" disabled={!picked.length} onClick={deletePicked}><IconTrash size={13} />XOÁ</button>
              <div className="grow" />
              <button className="icon-btn sm" title="Huỷ chọn" aria-label="Huỷ chọn" onClick={exitSelect}><IconFaXmark size={13} /></button>
            </div>
          ) : null}
          <div className="folders">
            {FolderChip("all", "TẤT CẢ", conversations.length)}
            {folders.map((fo) => FolderChip(fo.id, String(fo.name || "").toUpperCase(), countIn(fo.id), fo))}
            {addingFolder ? (
              <input className="chip-input" autoFocus placeholder="Tên thư mục…" value={folderName} maxLength={30}
                onChange={(e) => setFolderName(e.target.value)}
                onKeyDown={(e) => { if (e.nativeEvent.isComposing) return; if (e.key === "Enter") createFolder(); if (e.key === "Escape") { e.stopPropagation(); cancelFolder(); } }}
                onBlur={() => { if (folderName.trim()) createFolder(); else cancelFolder(); }} />
            ) : (
              <button className="chip chip-add" title="Thêm thư mục" aria-label="Thêm thư mục" onClick={startAddFolder}><IconPlus size={13} /></button>
            )}
          </div>

          <div className="conv-list">
            {visibleConvs.length === 0 && (
              <div className="empty-list">{q ? "KHÔNG TÌM THẤY HỘI THOẠI." : f !== "all" ? "CHƯA CÓ HỘI THOẠI. KÉO THẢ HỘI THOẠI VÀO ĐÂY." : "CHƯA CÓ HỘI THOẠI."}</div>
            )}
            {pinned.length > 0 && <div className="group-label">ĐÃ GHIM</div>}
            {pinned.map(ConvRow)}
            {pinned.length > 0 && recent.length > 0 && <div className="group-label">GẦN ĐÂY</div>}
            {recent.map((c, i) => ConvRow(c, i + pinned.length))}
            {!selecting && <button className="select-bottom" onClick={() => setSelecting(true)}><IconCheckSquare size={13} />CHỌN</button>}
          </div>

          <div className="sb-foot">
            <button className="me" onClick={() => openSettings("profile")} title="Hồ sơ">
              {profile.user_avatar ? <img className="avatar" src={profile.user_avatar} alt="" /> : <div className="avatar"><IconUser size={15} /></div>}
              <span className="me-name">{profile.user_name || "Bạn"}</span>
            </button>
            <button className="icon-btn" title="Cài đặt (Ctrl+,)" aria-label="Cài đặt" onClick={() => openSettings("general")}><IconGear size={17} /></button>
          </div>
        </aside>
      )}

      {}
      <main className="nx-main bg-app">
        <header className="header">
          <button className="icon-btn" title="Ẩn/hiện thanh bên (Ctrl+B)" aria-label="Ẩn/hiện thanh bên" onClick={() => setUi({ sidebarOpen: !ui.sidebarOpen })}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><rect width="18" height="18" x="3" y="3" rx="2" /><path d="M9 3v18" /></svg>
          </button>
          <div className="header-title">
            <div className="bot-mark app-logo"><img src="app-icon-26.png" srcSet="app-icon-26.png 1x, app-icon-60.png 2x" alt="" /></div>
            <div style={{ minWidth: 0 }}>
              <div className="header-name">{profile.bot_name || "Nexus AI"}</div>

            </div>
          </div>
          <div className="row-flex" style={{ gap: 2 }}>
            {!connected && <span className="badge off">MẤT KẾT NỐI</span>}
            {ui.inboxEnabled && (
              <button className="icon-btn bell" title="Bảng tin thông báo" aria-label="Bảng tin thông báo" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); const w = Math.min(380, window.innerWidth - 16); setMenu({ type: "inbox", x: r.right - w, y: r.bottom + 6 }); }}>
                <IconBell size={17} />{unread > 0 && <span className="dot">{unread > 99 ? "99+" : unread}</span>}
              </button>
            )}
            <button className="icon-btn" title="Cài đặt" aria-label="Cài đặt" onClick={() => openSettings("general")}><IconGear size={17} /></button>
            <button className="icon-btn" title="Giới thiệu" aria-label="Giới thiệu" onClick={() => openSettings("about")}><IconInfo size={17} /></button>
          </div>
        </header>

        <div className="scroll" ref={scrollRef} onScroll={(e) => { const el = e.currentTarget; nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 140; }}>
          <div className={"lane " + ui.chatWidth}>
            {messages.length === 0 && !isGenActive ? (
              <div className="hero">
                <div className="hero-mark app-logo"><img src="app-icon-60.png" srcSet="app-icon-60.png 1x, app-icon-128.png 2x" alt="" /></div>
                <h1>{profile.bot_name || "Nexus AI"}</h1>
                <p>{models.length ? "HỎI BẤT CỨ ĐIỀU GÌ, GỬI KÈM TỆP HOẶC BẬT TERMINAL ĐỂ MÌNH THAO TÁC TRÊN MÁY." : "THÊM API KEY CHO MỘT NHÀ CUNG CẤP ĐỂ BẮT ĐẦU TRÒ CHUYỆN."}</p>
                {!models.length && <button className="btn btn-primary btn-lg" onClick={() => openSettings("providers")}><IconServer size={14} />THÊM NHÀ CUNG CẤP</button>}
              </div>
            ) : (
              messages.filter((m) => !m.followup && !m.queued).map(Message)
            )}

            {messages.filter((m) => m.followup).map(Message)}
            {isGenActive && (
              <div className="row bot fresh">
                {liveText || liveToolsHere.length ? (
                  <div className={"bubble bot bg-card" + (isFormatted(liveText) || liveToolsHere.length ? " formatted" : "") + (liveToolsHere.some((t) => t.phase === "running" || t.phase === "pending") ? "" : " caret")} style={{ fontSize: msgSize }}>
                    <RichContent text={liveText} onLink={openLink} onCopy={copyText} copied={copied} liveTools={liveToolsHere} onApprove={approveTool} />
                  </div>
                ) : (
                  <div className="typing"><span className="wdots"><i /><i /><i /></span>
                    <span className="thinking">ĐANG SUY NGHĨ…<span className="sheen" aria-hidden="true"><span data-text="ĐANG SUY NGHĨ…" /></span></span>
                  </div>
                )}
                {elapsed > 90 && !liveText && !liveToolsHere.length && (
                  <div className="slow-note">MÁY CHỦ CHƯA TRẢ LỜI SAU {fmtDuration(elapsed)} — CÓ THỂ ĐANG QUÁ TẢI. BẠN CÓ THỂ BẤM DỪNG RỒI THỬ LẠI HOẶC ĐỔI MODEL.</div>
                )}
                <div className="meta">
                  <span className="tag"><span className="spinner" style={{ width: 10, height: 10, borderWidth: 1.5 }} />{fmtDuration(elapsed)}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {}
        <div className="composer-wrap">
          <div className={"composer-lane " + ui.chatWidth}>
            {queueRef.current.some((x) => x.convId === queueViewConvId) && (
              <div className="queue-panel">
                <button className="queue-head" onClick={() => setQueueOpen(!queueOpen)}>
                  <span>TIN NHẮN XẾP HÀNG</span><b>{queueRef.current.filter((x) => x.convId === queueViewConvId).length}</b>
                  <small>GỬI SAU KHI BOT TRẢ LỜI XONG</small><IconChevronDown size={14} />
                </button>
                {queueOpen && <div className="queue-list">
                  {queueRef.current.filter((x) => x.convId === queueViewConvId).map((item) => (
                    <div className="queue-item" key={item.id}>
                      {item.files.length > 0 && (item.files[0].kind === "image" ? <img className="queue-thumb" src={item.files[0].data || item.files[0].previewUrl} alt="" /> : item.files[0].kind === "video" ? <div className="queue-thumb file-thumb"><IconFilm size={18} /></div> : <div className="queue-thumb file-thumb"><IconFile size={18} /></div>)}
                      {queueEditId === item.id ? <div className="queue-edit-wrap">
                        <textarea className="queue-edit" value={queueEditText} onChange={(e) => setQueueEditText(e.target.value)} onKeyDown={(e) => {
                          if (e.nativeEvent.isComposing) return;
                          if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); saveQueued(item); }
                          else if (e.key === "Escape") { e.stopPropagation(); setQueueEditId(""); setQueueEditText(""); setQueueEditFiles([]); }
                        }} autoFocus />
                        <AttachmentEditor files={queueEditFiles} onOpen={openMediaPreview}
                          onRemove={(fl, i) => removeFile("queue", i)} onAdd={(list) => addFiles(list, "queue")} onReplace={(fl, i, list) => replaceFile("queue", i, list)} />                      </div> : <div className="queue-text">{item.rawText || item.files.map((f) => f.name).join(", ")}</div>}
                      <div className="queue-actions">
                        <button title="Gửi ngay vào lượt đang chạy" aria-label="Gửi ngay" onClick={() => sendQueuedNow(item)}><IconChevronRight size={15} /></button>
                        <button title={queueEditId === item.id ? "Lưu sửa" : "Sửa tin nhắn"} aria-label={queueEditId === item.id ? "Lưu sửa" : "Sửa tin nhắn"} onClick={() => queueEditId === item.id ? saveQueued(item) : editQueued(item)}>{queueEditId === item.id ? <IconCheck size={15} /> : <IconEdit size={15} />}</button>
                        <button title="Huỷ tin nhắn xếp hàng" aria-label="Huỷ tin nhắn xếp hàng" onClick={() => cancelQueued(item.id)}><IconTrash size={15} /></button>
                      </div>
                    </div>
                  ))}
                </div>}
              </div>
            )}
            <div className={"composer" + (dropping ? " drop" : "")}
              onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDropping(true); } }}
              onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDropping(false); }}
              onDrop={(e) => { e.stopPropagation(); if (e.dataTransfer.files.length) { e.preventDefault(); addFiles(e.dataTransfer.files); } setDropping(false); }}>
              {files.length > 0 && (
                <div className="files media-strip">
                  {files.map((fl) => (
                    <div key={fl.name + fl.size} className={"media-card " + fl.kind} onClick={() => (fl.kind === "image" || fl.kind === "video") && openMediaPreview(fl)}>
                      {fl.kind === "image" ? <img src={fl.previewUrl || fl.data} alt={fl.name} /> : fl.kind === "video" ? <VideoThumb file={fl} /> : <div className="media-file-icon"><IconFile size={22} /></div>}
                      <div className="media-info"><span>{fl.name}</span><small>{fmtBytes(fl.size)}</small></div>
                      <button className="media-remove" onClick={(e) => { e.stopPropagation(); if (fl.previewUrl) URL.revokeObjectURL(fl.previewUrl); setFiles((x) => x.filter((y) => !(y.name === fl.name && y.size === fl.size))); }} aria-label="Bỏ tệp"><IconX size={12} /></button>
                    </div>
                  ))}
                </div>
              )}
              <textarea ref={taRef} rows={1} value={input} dir="auto"
                placeholder={goalMode ? `Mô tả mục tiêu để ${profile.bot_name || "Nexus AI"} hoàn thành…` : `Gửi tin nhắn cho ${profile.bot_name || "Nexus AI"}…`}
                onChange={(e) => { setInput(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(220, e.target.scrollHeight) + "px"; }}
                onPaste={(e) => { if (e.clipboardData && e.clipboardData.files.length) { e.preventDefault(); addFiles(e.clipboardData.files); } }}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" || e.nativeEvent.isComposing) return;
                  if (ui.sendKey === "enter" && !e.shiftKey && !e.ctrlKey) { e.preventDefault(); send(); }
                  else if (ui.sendKey === "ctrl_enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); }
                }} />
              <div className="composer-bar">
                <input ref={fileRef} type="file" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
                <button className="icon-btn" title="Đính kèm tệp từ thiết bị (tối đa 5 GB)" aria-label="Đính kèm tệp"
                  onClick={() => bridgeRef.current && bridgeRef.current.chooseAttachments ? bridgeRef.current.chooseAttachments() : fileRef.current && fileRef.current.click()}><IconPaperclip size={16} /></button>
                <button className={"pill" + (goalMode ? " on" : "")} title="Chế độ mục tiêu" onClick={() => setGoalMode(!goalMode)}><IconTarget size={13} /><span>/GOAL</span></button>
                <button className={"pill" + (ui.toolsEnabled ? " on" : "")} title="Cho phép AI chạy lệnh terminal và quản lý file" onClick={() => setUi({ toolsEnabled: !ui.toolsEnabled })}>
                  <IconTerminal size={13} /><span>TERMINAL</span>
                </button>
                <button className={"pill" + (curModel ? "" : " warn")} title={curModel ? (curModel.provider_name || "") + " · " + curModel.id : "Chọn model"} aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ type: "model", x: r.left, y: r.top }); }}>
                  <IconBolt size={13} />
                  <span>{curModel ? (curModel.name || curModel.id) : "CHƯA CÓ MODEL"}</span>

                  <IconChevronDown size={13} />
                </button>
                <div className="grow" />
                {voice.state === "listening" && (
                  <span className="voice-chip"><span className="vu">{[0.5, 1, 0.7].map((k, i) => <i key={i} style={{ height: Math.max(3, Math.min(14, voice.level * k * 0.35)) }} />)}</span>ĐANG NGHE… BẤM ĐỂ DỪNG</span>
                )}
                {voice.state === "processing" && <span className="voice-chip" style={{ color: "var(--color-ink-secondary)", background: "color-mix(in srgb, var(--color-ink) 7%, transparent)" }}><span className="spinner" style={{ width: 11, height: 11 }} />ĐANG CHUYỂN GIỌNG NÓI…</span>}
                <button className={"icon-btn" + (voice.state === "listening" ? " rec" : "")} disabled={voice.state === "processing"}
                  title={voice.state === "listening" ? "Dừng ghi âm" : "Nhập bằng giọng nói (tiếng Việt)"} aria-label={voice.state === "listening" ? "Dừng ghi âm" : "Nhập bằng giọng nói"} onClick={toggleVoice}>
                  {voice.state === "listening" ? <IconSquare size={14} /> : <IconMic size={16} />}
                </button>
                {isGenActive && !canSend ? (
                  <button className="send stop" title="Dừng (Esc)" aria-label="Dừng" onClick={stop}><IconSquare size={16} /></button>
                ) : (
                  <button className="send" disabled={!canSend} title={isGenActive ? (ui.busySend === "queue" ? "Xếp hàng gửi sau" : "Đưa vào lượt đang trả lời") : "Gửi"} aria-label="Gửi" onClick={() => send()}>
                    <IconArrowUp size={17} />
                  </button>
                )}
              </div>
            </div>
            <div className="hint">
              {ui.sendKey === "enter" ? "ENTER ĐỂ GỬI · SHIFT+ENTER XUỐNG DÒNG" : "CTRL+ENTER ĐỂ GỬI · ENTER XUỐNG DÒNG"}
              {ui.toolsEnabled ? (ui.autoApprove ? " · AGENT ĐANG BẬT (TỰ DUYỆT)" : " · AGENT ĐANG BẬT") : ""}
            </div>
          </div>
        </div>
      </main>

      {}
      {menu && menu.type === "conv" && (
        <Popover anchor={menu} onClose={() => setMenu(null)}>
          <button className="mi" onClick={() => renameConv(menu.data)}><IconEdit size={15} />ĐỔI TÊN</button>
          <button className="mi" onClick={() => pinConv(menu.data)}><IconPin size={15} />{menu.data.is_pinned ? "BỎ GHIM" : "GHIM"}</button>
          <div className="msep" />
          <div className="mlabel">GÁN VÀO THƯ MỤC</div>
          <button className={"mi" + (!folderIds.has(menu.data.folder_id) ? " sel" : "")} onClick={() => moveConv(menu.data, "")}>
            <IconFolderOut size={15} />CHƯA GÁN{!folderIds.has(menu.data.folder_id) && <span className="end"><IconCheck size={14} /></span>}
          </button>
          {folders.map((fo) => (
            <button key={fo.id} className={"mi" + (menu.data.folder_id === fo.id ? " sel" : "")} onClick={() => moveConv(menu.data, fo.id)}>
              <IconFolder size={15} /><span className="truncate">{String(fo.name || "").toUpperCase()}</span>{menu.data.folder_id === fo.id && <span className="end"><IconCheck size={14} /></span>}
            </button>
          ))}
          <div className="msep" />
          <button className="mi" onClick={() => exportConv(menu.data, "md")}><IconDownload size={15} />XUẤT FILE (.MD)</button>
          <button className="mi danger" onClick={() => deleteConv(menu.data)}><IconTrash size={15} />XOÁ HỘI THOẠI</button>
        </Popover>
      )}

      {menu && menu.type === "move" && (
        <Popover anchor={menu} onClose={() => setMenu(null)}>
          <div className="mlabel">CHUYỂN {picked.length} HỘI THOẠI VÀO</div>
          <button className="mi" onClick={() => movePicked("")}><IconFolderOut size={15} />CHƯA GÁN</button>
          {folders.map((fo) => <button key={fo.id} className="mi" onClick={() => movePicked(fo.id)}><IconFolder size={15} /><span className="truncate">{String(fo.name || "").toUpperCase()}</span></button>)}
        </Popover>
      )}

      {menu && menu.type === "inbox" && (
        <Popover anchor={menu} onClose={() => { setMenu(null); saveInbox((list) => list.map((n) => ({ ...n, unread: false }))); }} className="inbox">
          <div className="inbox-head">
            <span style={{ fontSize: 12, fontWeight: 700, letterSpacing: ".05em" }}>THÔNG BÁO ({inbox.length})</span>
            <div className="row-flex" style={{ gap: 4 }}>
              <button className="btn btn-sm btn-ghost" disabled={!unread} onClick={() => saveInbox((list) => list.map((n) => ({ ...n, unread: false })))}>ĐÃ ĐỌC</button>
              <button className="btn btn-sm btn-ghost" disabled={!inbox.length} onClick={() => saveInbox([])}>XOÁ HẾT</button>
            </div>
          </div>
          <div className="inbox-list">
            {inbox.length === 0 && <div className="empty-list">CHƯA CÓ THÔNG BÁO.</div>}
            {inbox.map((n) => (
              <button key={n.id} className={"note " + n.kind + (n.unread ? " unread" : "")} onClick={() => { if (n.convId) openConv(n.convId); setMenu(null); saveInbox((list) => list.map((x) => (x.id === n.id ? { ...x, unread: false } : x))); }}>
                <span className="ni">{n.kind === "error" ? <IconAlert size={15} /> : n.kind === "success" ? <IconCheck size={15} /> : <IconInfo size={15} />}</span>
                <span style={{ flex: 1, minWidth: 0 }}><div className="nt">{n.text}</div><div className="nw">{fmtWhen(n.at)} · {fmtTime(n.at)}</div></span>
              </button>
            ))}
          </div>
        </Popover>
      )}

      {menu && menu.type === "folder" && (
        <Popover anchor={menu} onClose={() => setMenu(null)}>
          <button className="mi" onClick={() => renameFolder(menu.data)}><IconEdit size={15} />ĐỔI TÊN THƯ MỤC</button>
          <button className="mi danger" onClick={() => deleteFolder(menu.data)}><IconTrash size={15} />XOÁ THƯ MỤC</button>
        </Popover>
      )}

      {menu && menu.type === "model" && (
        <ModelPicker anchor={menu} onClose={() => setMenu(null)} models={models} sel={sel} reasoning={ui.reasoning}
          collapsed={ui.collapsedProviders || []} onToggleGroup={(id) => { const c = ui.collapsedProviders || []; setUi({ collapsedProviders: c.includes(id) ? c.filter((x) => x !== id) : [...c, id] }); }}
          onPick={(m) => { pickModel(m.provider_id, m.id); setMenu(null); }}
          onFavorite={(m) => bridgeRef.current && bridgeRef.current.setModelFavorite(m.db_id, !m.is_favorite)}
          onEffort={(id) => setUi({ reasoning: id })}
          onManage={() => openSettings("providers")} />
      )}

      {mediaPreview && <div className="media-lightbox" onClick={closeMediaPreview}>
        <button className="media-lightbox-close" aria-label="Đóng" onClick={closeMediaPreview}><IconX size={18} /></button>
        <img src={mediaPreview.previewSrc} alt={mediaPreview.name} onClick={(e) => e.stopPropagation()} onError={() => setMediaError("KHÔNG ĐỌC ĐƯỢC ẢNH NÀY.")} />
        {mediaError && <div className="media-error">{mediaError}<button onClick={(e) => { e.stopPropagation(); bridgeRef.current && bridgeRef.current.openMediaData(mediaPreview.name, mediaPreview.type || "application/octet-stream", mediaPreview.data || ""); }}>MỞ BẰNG ỨNG DỤNG HỆ THỐNG</button></div>}
        <div className="lb-name">{mediaPreview.name}</div>
      </div>}

      {settingsOpen && (
        <SettingsModal tab={settingsTab} setTab={setSettingsTab} onClose={() => setSettingsOpen(false)}
          ui={ui} setUi={setUi} skinKey={skinKey} onTheme={onTheme} profile={profile} saveProfile={saveProfile}
          providers={providers} testStatus={testStatus} setTestStatus={setTestStatusTracked}
          params={params} setParams={setParams} saveParams={saveParams} activeConvId={activeConvId}
          ask={ask} toast={toast} bridge={bridgeRef.current} dataInfo={dataInfo} refreshDataInfo={refreshDataInfo}
          onImportClick={() => importRef.current && importRef.current.click()} schedules={schedules} />
      )}
      {!startupDone && <div className="startup-progress" aria-live="polite"><span>{startup.label}</span><b>{startup.progress}%</b></div>}
      <input ref={importRef} type="file" accept=".json,application/json" hidden onChange={(e) => { importJson(e.target.files && e.target.files[0]); e.target.value = ""; }} />

      {dlg && <Dialog key={dlg.key} dlg={dlg} onClose={closeDlg} />}
      <ViewerHost />
      <Toasts items={toasts} onDismiss={dismissToast} />
    </div>
  );
}

function ModelPicker({ anchor, onClose, models, sel, reasoning, onPick, onFavorite, onEffort, onManage, collapsed, onToggleGroup }) {
  const [q, setQ] = useState("");
  const ql = q.trim().toLowerCase();
  const groups = [];
  (models || []).forEach((m) => {
    if (!m) return;
    let g = groups.find((x) => x.id === m.provider_id);
    if (!g) { g = { id: m.provider_id, name: String(m.provider_name || m.provider_id || ""), items: [] }; groups.push(g); }
    g.items.push(m);
  });
  groups.forEach((g) => g.items.sort((a, b) => Number(!!b.is_favorite) - Number(!!a.is_favorite) || String(a.name || a.id || "").localeCompare(String(b.name || b.id || ""))));

  const shown = groups.map((g) => {
    if (!ql) return g;
    if (g.name.toLowerCase().includes(ql)) return { ...g, forced: true };
    return { ...g, items: g.items.filter((m) => ((m.name || "") + " " + (m.id || "")).toLowerCase().includes(ql)), forced: true };
  }).filter((g) => g.items.length);
  const list = shown.reduce((a, g) => a.concat(g.items), []);
  return (
    <Popover anchor={anchor} onClose={onClose} up className="picker">
      {models.length > 0 ? (
        <React.Fragment>
          <div className="search" style={{ flex: "none" }}>
            <IconSearch size={14} />
            <input autoFocus placeholder={`Tìm model hoặc nhà cung cấp (${models.length})…`} value={q} onChange={(e) => setQ(e.target.value)}
              aria-label="Tìm model"
              onKeyDown={(e) => {
                if (e.nativeEvent.isComposing) return;
                if (e.key === "Enter" && list.length) {
                  e.preventDefault();
                  // Prefer a visible (non-collapsed) model so Enter doesn't pick something hidden in a closed group.
                  const vis = shown.find((g) => g.forced || !collapsed.includes(g.id));
                  onPick(vis ? vis.items[0] : list[0]);
                }
              }} />
          </div>
          <div className="picker-list">
            {shown.length === 0 && <div className="empty-list">KHÔNG TÌM THẤY MODEL.</div>}
            {shown.map((g) => {
              const open = g.forced || !collapsed.includes(g.id);
              return (
                <div key={g.id} className="pgroup">
                  <button className="pgroup-head" onClick={() => onToggleGroup(g.id)} aria-expanded={open}>
                    <IconChevronDown size={13} className={"chev" + (open ? "" : " shut")} />
                    <span className="truncate provider-name">{g.name}</span>
                    <span className="cnt">{g.items.length}</span>
                  </button>
                  {open && (
                    <div className="pgroup-body">
                      {g.items.map((m) => {
                        const on = m.provider_id === sel.provider && m.id === sel.model;
                        return (
                          <div key={g.id + "/" + (m.db_id || m.id)} className={"mrow" + (on ? " sel" : "")} title={m.id}>
                            <button className="model-pick" onClick={() => onPick(m)}>
                              <span className="mname">{m.name || m.id}</span>
                              {on && <IconCheck size={14} style={{ color: "var(--color-accent)" }} />}
                            </button>
                            <button className={"model-star" + (m.is_favorite ? " on" : "")} title={m.is_favorite ? "Bỏ yêu thích" : "Yêu thích model"}
                              aria-label={m.is_favorite ? "Bỏ yêu thích" : "Yêu thích model"} aria-pressed={m.is_favorite ? "true" : "false"}
                              onClick={(e) => { e.stopPropagation(); onFavorite(m); }}>
                              <IconStar size={15} filled={m.is_favorite} />
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          {!modelHasEffort(sel.model) && <div>
            <div className="mlabel" style={{ paddingLeft: 2 }}>MỨC SUY LUẬN</div>
            <div className="effort">
              {EFFORTS.map((e) => <button key={e.id} aria-pressed={reasoning === e.id ? "true" : "false"} onClick={() => onEffort(e.id)}>{e.label}</button>)}
            </div>
          </div>}
        </React.Fragment>
      ) : (
        <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10, alignItems: "flex-start" }}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>CHƯA CÓ MODEL NÀO</div>
          <div className="muted" style={{ fontSize: 12 }}>Model chỉ hiện sau khi nhà cung cấp kiểm tra kết nối thành công.</div>
        </div>
      )}
      <div className="msep" />
      <button className="mi" onClick={onManage}><IconServer size={15} />QUẢN LÝ NHÀ CUNG CẤP<span className="end"><IconChevronRight size={14} /></span></button>
    </Popover>
  );
}
