/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
const TELEGRAM_URL = "https://t.me/htios2590";
const IMG_MAX_BYTES = 15 * 1024 * 1024;
const IMG_MAX_DATAURL = 3 * 1024 * 1024;
const URL_RE = /^https?:\/\/\S+$/i;

function pickImage(e, toast, maxW, maxH, quality, done) {
  const f = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!f) return;
  const fail = (msg) => { if (toast) toast("error", msg); };
  if (!/^image\//i.test(f.type || "")) { fail("TỆP ĐÃ CHỌN KHÔNG PHẢI ẢNH."); return; }
  if (f.size > IMG_MAX_BYTES) { fail("ẢNH QUÁ LỚN (TỐI ĐA 15 MB)."); return; }
  try {
    compressImage(f, maxW, maxH, quality, (url) => {
      if (typeof url !== "string" || !/^data:image\//i.test(url)) { fail("KHÔNG ĐỌC ĐƯỢC ẢNH."); return; }
      if (url.length > IMG_MAX_DATAURL) { fail("ẢNH QUÁ LỚN SAU KHI NÉN."); return; }
      done(url);
    });
  } catch (err) { fail("KHÔNG ĐỌC ĐƯỢC ẢNH."); }
}

function toNum(v, fallback) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}


function Row({ title, children, col }) {
  return (
    <div className={"srow" + (col ? " col" : "")}>
      <div className="t">{title}</div>
      {children}
    </div>
  );
}

function SettingsModalView(props) {
  const { tab, setTab, onClose, ui, setUi, skinKey, onTheme, profile, saveProfile, providers, testStatus, setTestStatus,
    params, setParams, saveParams, activeConvId, ask, toast, bridge, dataInfo, refreshDataInfo, onImportClick, schedules } = props;

  const tabs = [
    { id: "general", label: "CÀI ĐẶT CHUNG", icon: <IconSliders size={16} /> },
    { id: "appearance", label: "GIAO DIỆN", icon: <IconPalette size={16} /> },
    { id: "profile", label: "HỒ SƠ", icon: <IconUser size={16} /> },
    { id: "providers", label: "NHÀ CUNG CẤP", icon: <IconServer size={16} /> },
    { id: "params", label: "THAM SỐ HỘI THOẠI", icon: <IconSparkles size={16} /> },
    { id: "data", label: "LƯU TRỮ & DỮ LIỆU", icon: <IconDatabase size={16} /> },
    { id: "about", label: "GIỚI THIỆU", icon: <IconInfo size={16} /> }
  ];

  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    const key = (e) => { if (e.key === "Escape" && !document.querySelector(".dialog, .font-dialog")) onCloseRef.current(); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  useEffect(() => { if (tab === "data") refreshDataInfo(); }, [tab]);

  return (
    <div className="scrim glass" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal settings" role="dialog" aria-modal="true">
        <button className="icon-btn s-close" onClick={onClose} title="Đóng (Esc)" aria-label="Đóng"><IconX size={18} /></button>

        <div className="s-nav">
          <div className="s-bot">
            <div className="bot-mark app-logo"><img src="app-icon-32.png" srcSet="app-icon-32.png 1x, app-icon-64.png 2x" alt="" /></div>
            <div className="grow">
              <div className="n">{profile.bot_name || "Nexus AI"}</div>
              <div className="online"><i />ONLINE</div>
            </div>
          </div>
          <div className="s-tabs" role="tablist">
            {tabs.map((t) => (
              <button key={t.id} role="tab" className="s-tab" aria-selected={tab === t.id ? "true" : "false"} onClick={() => setTab(t.id)}>
                {t.icon}<span>{t.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="s-body">
          {tab === "general" && <GeneralPage ui={ui} setUi={setUi} schedules={schedules} bridge={bridge} />}
          {tab === "appearance" && <AppearancePage ui={ui} setUi={setUi} skinKey={skinKey} onTheme={onTheme} profile={profile} saveProfile={saveProfile} toast={toast} />}
          {tab === "profile" && <ProfilePage profile={profile} saveProfile={saveProfile} toast={toast} />}
          {tab === "providers" && <ProvidersPage providers={providers} testStatus={testStatus} setTestStatus={setTestStatus} ask={ask} bridge={bridge} />}
          {tab === "params" && <ParamsPage params={params || {}} setParams={setParams} saveParams={saveParams} />}
          {tab === "data" && <DataPage activeConvId={activeConvId} ask={ask} bridge={bridge} dataInfo={dataInfo || {}} refreshDataInfo={refreshDataInfo} onImportClick={onImportClick} />}
          {tab === "about" && <AboutPage bridge={bridge} />}
        </div>
      </div>
    </div>
  );
}

function PageHead({ title, children }) {
  return <div className="s-head"><h2>{title}</h2>{children}</div>;
}

function GeneralPage({ ui, setUi, schedules, bridge }) {
  return (
    <div className="s-page">
      <PageHead title="CÀI ĐẶT CHUNG" />
      <div className="group">
        <div className="group-title">NHẬP LIỆU</div>
        <div className="card">
          <Row title="GỬI TIN NHẮN BẰNG">
            <Segmented value={ui.sendKey} onChange={(v) => setUi({ sendKey: v })}
              options={[{ id: "enter", label: "ENTER" }, { id: "ctrl_enter", label: "CTRL+ENTER" }]} />
          </Row>
          <Row title="KHI BOT ĐANG TRẢ LỜI">
            <Segmented value={ui.busySend} onChange={(value) => setUi({ busySend: value })}
              options={[{ id: "queue", label: "XẾP HÀNG" }, { id: "steer", label: "ĐƯA VÀO LƯỢT ĐANG CHẠY" }]} />
          </Row>
        </div>
      </div>
      <div className="group">
        <div className="group-title">THÔNG BÁO</div>
        <div className="card">
          <Row title="THÔNG BÁO WINDOWS"><Switch checked={ui.notifyDone} onChange={(v) => setUi({ notifyDone: v })} /></Row>
          <Row title="ÂM THANH THÔNG BÁO"><Switch checked={ui.notifySound} onChange={(v) => setUi({ notifySound: v })} /></Row>
          <Row title="BẢNG TIN THÔNG BÁO"><Switch checked={ui.inboxEnabled} onChange={(v) => setUi({ inboxEnabled: v })} /></Row>
        </div>
      </div>
      <div className="group">
        <div className="group-title">AI AGENT</div>
        <div className="card">
          <Row title="TOOL CALLS & TERMINAL"><Switch checked={ui.toolsEnabled} onChange={(v) => setUi({ toolsEnabled: v })} /></Row>
          <Row title="TỰ ĐỘNG DUYỆT LỆNH CÓ RỦI RO"><Switch checked={ui.autoApprove} disabled={!ui.toolsEnabled} onChange={(v) => setUi({ autoApprove: v })} /></Row>
          <Row title="BỘ NHỚ, AGENTS & SKILLS">
            <button className="btn" disabled={!bridge} onClick={() => bridge && bridge.openAgentData()}><IconFolder size={14} />MỞ THƯ MỤC</button>
          </Row>
        </div>
      </div>
      <SchedulesCard schedules={schedules} bridge={bridge} />
      <div className="group">
        <div className="group-title">TRÒ CHUYỆN</div>
        <div className="card">
          <Row title="TỰ CUỘN XUỐNG KHI CÓ TIN MỚI"><Switch checked={ui.autoScroll} onChange={(v) => setUi({ autoScroll: v })} /></Row>
          <Row title="HIỆN THỜI GIAN XỬ LÝ"><Switch checked={ui.showDuration} onChange={(v) => setUi({ showDuration: v })} /></Row>
          <Row title="NỀN KHUNG TRẢ LỜI CỦA AI"><Switch checked={ui.botBubble !== false} onChange={(v) => setUi({ botBubble: v })} /></Row>
        </div>
      </div>
    </div>
  );
}

function SchedulesCard({ schedules, bridge }) {
  if (!schedules || !schedules.length) return null;
  return (
    <div className="group">
      <div className="group-title">LỊCH ĐÃ ĐẶT ({schedules.length})</div>
      <div className="card">
        {schedules.map((s) => (
          <div key={s.id} className="sched">
            <IconClock size={15} style={{ color: "var(--color-accent)", flexShrink: 0 }} />
            <div style={{ minWidth: 0, flex: 1 }}>
              <div className="mono truncate keep-case" title={s.command}>{s.command}</div>
              <div className="tiny keep-case">#{s.id} · {String(s.next_run || "").replace("T", " ")}{s.every ? " · lặp mỗi " + s.every + "s" : ""}</div>
            </div>
            <button className="btn btn-sm btn-danger" onClick={() => bridge && bridge.cancelSchedule(s.id)}>HUỶ</button>
          </div>
        ))}
      </div>
    </div>
  );
}

function SkinPreview({ k }) {
  return <ThemePreview skin={SKINS[k] || {}} />;
}

const SETTINGS_VALUE_PROPS = [
  "tab", "ui", "skinKey", "profile", "providers", "testStatus", "params",
  "activeConvId", "bridge", "dataInfo", "schedules"
];

const SettingsModal = React.memo(SettingsModalView, (prev, next) =>
  SETTINGS_VALUE_PROPS.every((key) => Object.is(prev[key], next[key]))
);

const FONT_SAMPLE = "Aa Ăâ Êê Ôô Ơơ Ưư Đđ";
const FONT_LINE = "Xin chào, đây là bản xem thử";

const FontCard = React.memo(function FontCard({ id, active, onPick }) {
  const f = FONTS[id];
  return (
    <button className="font-opt" aria-pressed={active ? "true" : "false"} onClick={() => onPick(id)}>
      <span className="fs" style={{ fontFamily: f.stack }}>{FONT_SAMPLE}</span>
      <span className="fm" style={{ fontFamily: f.stack }}>{FONT_LINE}</span>
      <span className="fl">{f.label}</span>
    </button>
  );
});

const FontGrid = React.memo(function FontGrid({ active, onPick }) {
  return FONT_GROUPS.map((g) => {
    const ids = Object.keys(FONTS).filter((k) => FONTS[k].group === g.id);
    if (!ids.length) return null;
    return (
      <div key={g.id} className="font-group">
        <div className="font-group-title">{g.label}<span>{ids.length}</span></div>
        <div className="fonts">
          {ids.map((k) => <FontCard key={k} id={k} active={active === k} onPick={onPick} />)}
        </div>
      </div>
    );
  });
});

function FontPicker({ font, setUi }) {
  const [shown, setShown] = useState(font);
  const [open, setOpen] = useState(false);
  useEffect(() => { setShown(font); }, [font]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);
  const pick = useCallback((k) => {
    setShown(k);
    applyFont(k);
    React.startTransition(() => setUi({ font: k }));
    setOpen(false);
  }, [setUi]);
  const f = FONTS[shown] || FONTS.skin;
  return (
    <div className="font-picker compact">
      <button className="font-current" onClick={() => setOpen(true)}>
        <span className="font-current-mark" style={{ fontFamily: f.stack }}>Aa</span>
        <span className="font-current-copy">
          <b>{f.label}</b>
          <small style={{ fontFamily: f.stack }}>Nexus AI · Ăă Ââ Đđ 0123</small>
        </span>
        <span className="font-current-action">CHỌN PHÔNG CHỮ <IconChevronRight size={14} /></span>
      </button>
      {open && <div className="font-dialog-scrim" onMouseDown={(e) => { if (e.target === e.currentTarget) setOpen(false); }}>
        <div className="font-dialog" role="dialog" aria-modal="true">
          <div className="font-dialog-head">
            <div><b>CHỌN PHÔNG CHỮ</b><small>{Object.keys(FONTS).length} phông chữ có sẵn</small></div>
            <button className="icon-btn" onClick={() => setOpen(false)} aria-label="Đóng"><IconX size={17} /></button>
          </div>
          <div className="font-dialog-body"><FontGrid active={shown} onPick={pick} /></div>
        </div>
      </div>
      }
    </div>
  );
}

function AppearancePage({ ui, setUi, skinKey, onTheme, profile, saveProfile, toast }) {
  const bannerRef = useRef(null);
  return (
    <div className="s-page">
      <PageHead title="GIAO DIỆN" />
      <div className="group">
        <div className="group-title">SÁNG HOẶC TỐI</div>
        <div className="card">
          <Row title="CHẾ ĐỘ">
            <Segmented value={ui.themeMode} onChange={(v) => setUi({ themeMode: v })}
              options={[{ id: "system", label: "HỆ THỐNG", icon: <IconMonitor size={14} /> }, { id: "light", label: "SÁNG", icon: <IconSun size={14} /> }, { id: "dark", label: "TỐI", icon: <IconMoon size={14} /> }, { id: "custom", label: "TUỲ CHỌN", icon: <IconPalette size={14} /> }]} />
          </Row>
        </div>
      </div>

      <div className="group">
        <div className="group-title">CHỦ ĐỀ</div>
        <div className="nexus-skin-picker" role="radiogroup" aria-label="Chủ đề">
          {SKIN_KEYS.map((k) => {
            const selected = k === skinKey;
            return (
            <button key={k} type="button" role="radio" aria-checked={selected} onClick={() => onTheme(k)}
              title={SKINS[k].name} className="nexus-skin-card">
              <span className={"nexus-skin-frame" + (selected ? " selected" : "")}>
                <SkinPreview k={k} />
                {selected && <span aria-hidden="true" data-skin-check="" className="nexus-skin-check"><IconCheck size={12} strokeWidth={2.5} /></span>}
              </span>
              <span className="nexus-skin-name">{SKINS[k].name}</span>
            </button>
          )})}
        </div>
      </div>

      <div className="group">
        <div className="group-title">PHÔNG CHỮ GIAO DIỆN</div>
        <FontPicker font={ui.font} setUi={setUi} />
      </div>

      <div className="group">
        <div className="group-title">TRÒ CHUYỆN</div>
        <div className="card">
          <Row title="ĐỘ RỘNG KHUNG CHAT">
            <Segmented value={ui.chatWidth} onChange={(v) => setUi({ chatWidth: v })}
              options={[{ id: "standard", label: "TIÊU CHUẨN" }, { id: "full", label: "TOÀN CHIỀU RỘNG" }]} />
          </Row>
          <Row title="CỠ CHỮ TIN NHẮN">
            <Segmented value={ui.fontSize} onChange={(v) => setUi({ fontSize: v })}
              options={[{ id: "sm", label: "NHỎ" }, { id: "md", label: "VỪA" }, { id: "lg", label: "LỚN" }]} />
          </Row>
        </div>
      </div>

      <div className="group">
        <div className="group-title">HÌNH ẢNH THANH BÊN</div>
        <div className="card">
          <div className="srow">
            <div className="row-flex">
              <div style={{ width: 96, height: 54, flexShrink: 0, borderRadius: 10, overflow: "hidden", border: "1px solid var(--color-hairline)", background: "var(--color-inset)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                {profile.sidebar_banner ? <img src={profile.sidebar_banner} alt="" style={{ width: "100%", height: "100%", objectFit: "cover" }} /> : <IconImage size={18} style={{ color: "var(--color-ink-tertiary)" }} />}
              </div>
            </div>
            <div className="row-flex">
              <input ref={bannerRef} type="file" accept="image/*" hidden onChange={(e) =>
                pickImage(e, toast, 800, 360, 0.85, (url) => saveProfile({ sidebar_banner: url }, "ĐÃ CẬP NHẬT ẢNH THANH BÊN."))} />
              <button className="btn" onClick={() => bannerRef.current && bannerRef.current.click()}><IconUpload size={14} />ĐỔI ẢNH</button>
              {profile.sidebar_banner && <button className="btn btn-danger" onClick={() => saveProfile({ sidebar_banner: "" }, "ĐÃ GỠ ẢNH THANH BÊN.")}>GỠ</button>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ProfilePage({ profile, saveProfile, toast }) {
  const [form, setForm] = useState({ user_name: profile.user_name, user_email: profile.user_email, about_me: profile.about_me, bot_name: profile.bot_name });
  const avatarRef = useRef(null);
  useEffect(() => { setForm({ user_name: profile.user_name, user_email: profile.user_email, about_me: profile.about_me, bot_name: profile.bot_name }); },
    [profile.user_name, profile.user_email, profile.about_me, profile.bot_name]);
  const setField = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const dirty = ["user_name", "user_email", "about_me", "bot_name"].some((k) => (form[k] || "").trim() !== (profile[k] || "").trim());
  const emailTrim = (form.user_email || "").trim();
  const emailOk = !emailTrim || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailTrim);
  const save = () => {
    if (!dirty) return;
    if (!emailOk) { toast && toast("error", "EMAIL KHÔNG HỢP LỆ."); return; }
    saveProfile({
      user_name: (form.user_name || "").trim(),
      user_email: emailTrim,
      about_me: (form.about_me || "").trim(),
      bot_name: (form.bot_name || "").trim() || "Nexus AI"
    }, "ĐÃ LƯU HỒ SƠ.");
  };
  return (
    <div className="s-page">
      <PageHead title="HỒ SƠ" />
      <div className="group">
        <div className="group-title">VỀ BẠN</div>
        <div className="card">
          <div className="srow">
            <div className="row-flex" style={{ gap: 14 }}>
              {profile.user_avatar ? <img src={profile.user_avatar} alt="" style={{ width: 56, height: 56, flexShrink: 0, borderRadius: "50%", objectFit: "cover", boxShadow: "0 0 0 2px var(--color-accent)" }} />
                : <div className="avatar" style={{ width: 56, height: 56, flexShrink: 0 }}><IconUser size={26} /></div>}
              <div className="row-flex">
                <input ref={avatarRef} type="file" accept="image/*" hidden onChange={(e) =>
                  pickImage(e, toast, 256, 256, 0.88, (url) => saveProfile({ user_avatar: url }, "ĐÃ CẬP NHẬT ẢNH ĐẠI DIỆN."))} />
                <button className="btn" onClick={() => avatarRef.current && avatarRef.current.click()}><IconUpload size={14} />ĐỔI ẢNH</button>
                {profile.user_avatar && <button className="btn btn-danger" onClick={() => saveProfile({ user_avatar: "" }, "ĐÃ GỠ ẢNH ĐẠI DIỆN.")}>GỠ</button>}
              </div>
            </div>
          </div>
          <div className="srow col">
            <div className="form-2col">
              <div><label className="label">TÊN CỦA BẠN</label><input className="field" value={form.user_name || ""} maxLength={60} onChange={(e) => setField("user_name", e.target.value)} /></div>
              <div><label className="label">EMAIL</label><input className="field" type="email" value={form.user_email || ""} maxLength={120} onChange={(e) => setField("user_email", e.target.value)}
                aria-invalid={emailOk ? "false" : "true"} style={emailOk ? null : { borderColor: "var(--color-danger)" }} /></div>
            </div>
          </div>
          <div className="srow col">
            <label className="label" style={{ marginBottom: 0 }}>GIỚI THIỆU VỀ TÔI (BOT SẼ GHI NHỚ)</label>
            <textarea className="field" rows={4} value={form.about_me || ""} maxLength={4000} onChange={(e) => setField("about_me", e.target.value)} />
          </div>
        </div>
      </div>
      <div className="group">
        <div className="group-title">BOT CỦA BẠN</div>
        <div className="card">
          <div className="srow col">
            <label className="label" style={{ marginBottom: 0 }}>TÊN BOT</label>
            <input className="field" value={form.bot_name || ""} maxLength={40} placeholder="Nexus AI" onChange={(e) => setField("bot_name", e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") save(); }} />
          </div>
        </div>
        <div className="page-foot"><button className="btn btn-primary btn-lg" disabled={!dirty || !emailOk} onClick={save}><IconCheck size={14} />LƯU</button></div>
      </div>
    </div>
  );
}

function ProvidersPage({ providers, testStatus, setTestStatus, ask, bridge }) {
  const [open, setOpen] = useState(null);
  const [inputs, setInputs] = useState({});
  const [adding, setAdding] = useState(false);
  const [nw, setNw] = useState({ name: "", url: "", key: "", show: false });
  const [filter, setFilter] = useState("");

  const statusMap = testStatus || {};
  const setIn = (id, patch) => setInputs((p) => ({ ...p, [id]: { ...(p[id] || {}), ...patch } }));
  const urlOf = (p) => {
    if (p.is_builtin) return "";
    const inp = inputs[p.id] || {};
    return String(inp.base_url !== undefined ? inp.base_url : (p.base_url || "")).trim();
  };
  const isBusy = (p) => !!(statusMap[p.id] && statusMap[p.id].loading);
  // Custom providers: a non-URL in arg2 is treated as an API key by the backend, so block invalid URLs here.
  const urlOkFor = (p) => p.is_builtin || URL_RE.test(urlOf(p));
  const test = (p) => {
    if (!bridge || isBusy(p) || !urlOkFor(p)) return;
    const inp = inputs[p.id] || {};
    setTestStatus((s) => ({ ...s, [p.id]: { loading: true } }));
    bridge.testProviderConnection(p.id, urlOf(p), (inp.api_key || "").trim());
  };
  const save = (p) => {
    if (!bridge || isBusy(p) || !urlOkFor(p)) return;
    const inp = inputs[p.id] || {};
    setTestStatus((s) => ({ ...s, [p.id]: { loading: true } }));
    bridge.saveProviderConfig(p.id, String(inp.name !== undefined ? inp.name : (p.name || "")).trim(), urlOf(p), (inp.api_key || "").trim());
    setIn(p.id, { api_key: "" });
  };
  const del = async (p) => {
    const ok = await ask({ title: "XOÁ NHÀ CUNG CẤP " + String(p.name || p.id) + "?", message: "API key và danh sách model của nhà cung cấp này sẽ bị xoá khỏi máy.", danger: true, okText: "XOÁ" });
    if (ok && bridge) { bridge.deleteProvider(p.id); setOpen((o) => (o === p.id ? null : o)); }
  };
  const urlValid = URL_RE.test(nw.url.trim());
  const add = () => {
    if (!bridge || !nw.name.trim() || !urlValid) return;
    bridge.addProvider(nw.name.trim(), nw.url.trim(), nw.key.trim());
    setAdding(false); setNw({ name: "", url: "", key: "", show: false });
  };
  const q = filter.trim().toLowerCase();
  const list = (providers || []).filter((p) => p && (!q || String(p.name || "").toLowerCase().includes(q)))
    .slice().sort((a, b) => (!!a.is_builtin - !!b.is_builtin) || (!!b.verified - !!a.verified) || String(a.name || "").localeCompare(String(b.name || "")));

  return (
    <div className="s-page">
      <PageHead title="NHÀ CUNG CẤP">
        <button className="btn btn-primary" onClick={() => { setAdding((a) => !a); setNw({ name: "", url: "", key: "", show: false }); }}>{adding ? <IconX size={14} /> : <IconPlus size={14} />}{adding ? "HUỶ" : "THÊM"}</button>
      </PageHead>

      {adding && (
        <div className="prov open">
          <div className="prov-body" style={{ paddingTop: 16 }}>
            <div className="prov-name">NHÀ CUNG CẤP MỚI (OPENAI COMPATIBLE)</div>
            <div><label className="label">TÊN</label><input className="field" autoFocus value={nw.name} maxLength={40} placeholder="9Router, vLLM..." onChange={(e) => { const v = e.target.value; setNw((s) => ({ ...s, name: v })); }} /></div>
            <div><label className="label">URL API</label><input className="field mono" value={nw.url} placeholder="https://example.com/v1" spellCheck={false} onChange={(e) => { const v = e.target.value; setNw((s) => ({ ...s, url: v })); }}
              style={nw.url && !urlValid ? { borderColor: "var(--color-danger)" } : null} /></div>
            <div><label className="label">API KEY</label>
              <div className="lock">
                <input className="field" type={nw.show ? "text" : "password"} value={nw.key} placeholder="sk-..." style={{ minWidth: 0 }} autoComplete="off" spellCheck={false}
                  onChange={(e) => { const v = e.target.value; setNw((s) => ({ ...s, key: v })); }}
                  onKeyDown={(e) => { if (e.key === "Enter") add(); }} />
                <button type="button" className="icon-btn" onClick={() => setNw((s) => ({ ...s, show: !s.show }))} aria-label={nw.show ? "Ẩn key" : "Hiện key"} aria-pressed={nw.show ? "true" : "false"}>{nw.show ? <IconEyeOff size={16} /> : <IconEye size={16} />}</button>
              </div>
            </div>
            <div className="row-flex"><button className="btn btn-primary" disabled={!nw.name.trim() || !urlValid || !bridge} onClick={add}><IconPlus size={14} />THÊM & KIỂM TRA</button></div>
          </div>
        </div>
      )}

      <div className="search" style={{ flex: "none" }}>
        <IconSearch size={14} />
        <input placeholder="Tìm nhà cung cấp..." value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {list.map((p) => {
          const isOpen = open === p.id;
          const inp = inputs[p.id] || {};
          const st = statusMap[p.id];
          const busy = !!(st && st.loading);
          const urlBad = !urlOkFor(p);
          const badge = p.verified ? <span className="badge ok"><IconCheck size={11} />ĐÃ KẾT NỐI · {p.model_count || 0} MODEL</span>
            : p.has_key ? <span className="badge warn">CHƯA KẾT NỐI</span>
            : (p.provider_type === "ollama" || p.id === "lmstudio") ? <span className="badge neutral">CỤC BỘ</span>
            : <span className="badge off">CHƯA CÓ KEY</span>;
          return (
            <div key={p.id} className={"prov" + (isOpen ? " open" : "")}>
              <button className="prov-head" onClick={() => setOpen(isOpen ? null : p.id)} aria-expanded={isOpen}>
                <span className={"prov-name grow truncate" + (p.is_builtin ? "" : " keep-case")} title={p.name}>{p.name || p.id}</span>
                {p.is_builtin ? <span className="badge neutral">MẶC ĐỊNH</span> : <span className="badge custom">CUSTOM</span>}
                {badge}
                <IconChevronDown size={16} className={"chev" + (isOpen ? " open" : "")} />
              </button>
              {isOpen && (
                <div className="prov-body">
                  {!p.is_builtin && (
                    <div>
                      <label className="label">TÊN NHÀ CUNG CẤP</label>
                      <input className="field" value={inp.name !== undefined ? inp.name : (p.name || "")} maxLength={80}
                        onChange={(e) => setIn(p.id, { name: e.target.value })} />
                    </div>
                  )}
                  <div>
                    <label className="label">URL API</label>
                    {p.is_builtin ? (
                      <div className="lock" title="URL của nhà cung cấp mặc định không thể sửa">
                        <input className="field mono" readOnly value={p.base_url || ""} style={{ minWidth: 0 }} />
                        <span className="icon-btn" style={{ cursor: "default" }}><IconLock size={15} /></span>
                      </div>
                    ) : (
                      <input className="field mono" value={inp.base_url !== undefined ? inp.base_url : (p.base_url || "")} placeholder="https://example.com/v1"
                        onChange={(e) => setIn(p.id, { base_url: e.target.value })} aria-invalid={urlBad ? "true" : "false"}
                        style={urlBad ? { borderColor: "var(--color-danger)" } : null} />
                    )}
                  </div>
                  <div>
                    <label className="label">API KEY {p.has_key ? "(ĐỂ TRỐNG = GIỮ KEY CŨ)" : ""}</label>
                    <div className="lock">
                      <input className="field mono" type={inp.show ? "text" : "password"} value={inp.api_key || ""} style={{ minWidth: 0 }}
                        placeholder={p.has_key ? "••••••••••••••••••••" : "Nhập API key..."} autoComplete="off" spellCheck={false}
                        onChange={(e) => setIn(p.id, { api_key: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") save(p); }} />
                      <button type="button" className="icon-btn" onClick={() => setIn(p.id, { show: !inp.show })} aria-label={inp.show ? "Ẩn key" : "Hiện key"} aria-pressed={inp.show ? "true" : "false"}>{inp.show ? <IconEyeOff size={16} /> : <IconEye size={16} />}</button>
                    </div>
                  </div>
                  {st && (
                    <div className={"result " + (st.loading ? "wait" : st.success ? "ok" : "bad")} role="status">
                      {st.loading ? <span className="spinner" /> : st.success ? <IconCheck size={15} /> : <IconAlert size={15} />}
                      {st.loading ? <span>ĐANG KIỂM TRA KẾT NỐI…</span>
                        : <span className="keep-case" style={{ minWidth: 0, overflowWrap: "anywhere" }}>{String(st.message || "")}</span>}
                    </div>
                  )}
                  <div className="row-flex">
                    <button className="btn btn-primary" disabled={busy || urlBad || !bridge} onClick={() => save(p)}><IconCheck size={14} />LƯU</button>
                    <button className="btn" disabled={busy || urlBad || !bridge} onClick={() => test(p)}>
                      {busy ? <span className="spinner" /> : <IconRefresh size={14} />}KIỂM TRA KẾT NỐI
                    </button>
                    <div className="grow" />
                    {!p.is_builtin && <button className="btn btn-danger" disabled={busy} onClick={() => del(p)}><IconTrash size={14} />XOÁ NHÀ CUNG CẤP</button>}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ParamsPage({ params, setParams, saveParams }) {
  const temperature = Math.min(2, Math.max(0, toNum(params.temperature, 0.7)));
  const maxTokens = Math.min(32768, Math.max(256, Math.round(toNum(params.maxTokens, 4096))));
  const topP = Math.min(1, Math.max(0.05, toNum(params.topP, 1)));
  const contextLimit = Math.min(100, Math.max(2, Math.round(toNum(params.contextLimit, 20))));
  const setNum = (key, raw, fallback, isInt) => {
    const n = isInt ? parseInt(raw, 10) : parseFloat(raw);
    setParams({ [key]: Number.isFinite(n) ? n : fallback });
  };
  const saveRef = useRef(saveParams);
  saveRef.current = saveParams;
  const save = () => {
    // Normalize first so the bridge never receives NaN / out-of-range numbers.
    // saveParams closes over the parent's current params, so after a correction
    // wait for the re-render and call the fresh saveParams.
    const fixed = temperature !== params.temperature || maxTokens !== params.maxTokens
      || topP !== params.topP || contextLimit !== params.contextLimit;
    if (!fixed) { saveParams(); return; }
    setParams({ temperature, maxTokens, topP, contextLimit });
    setTimeout(() => saveRef.current && saveRef.current(), 0);
  };
  return (
    <div className="s-page">
      <PageHead title="THAM SỐ HỘI THOẠI" />
      <div className="card">
        <div className="srow col">
          <label className="label" style={{ marginBottom: 0 }}>SYSTEM PROMPT (CHO HỘI THOẠI NÀY)</label>
          <textarea className="field" rows={5} value={params.systemPrompt || ""} onChange={(e) => setParams({ systemPrompt: e.target.value })} />
        </div>
        <div className="srow col">
          <div className="kv"><span>TEMPERATURE</span><b>{temperature.toFixed(2)}</b></div>
          <input className="range" type="range" min="0" max="2" step="0.05" value={temperature} onChange={(e) => setNum("temperature", e.target.value, 0.7, false)} />
        </div>
        <div className="srow col">
          <div className="kv"><span>MAX TOKENS</span><b>{maxTokens}</b></div>
          <input className="range" type="range" min="256" max="32768" step="256" value={maxTokens} onChange={(e) => setNum("maxTokens", e.target.value, 4096, true)} />
        </div>
        <div className="srow col">
          <div className="kv"><span>TOP P</span><b>{topP.toFixed(2)}</b></div>
          <input className="range" type="range" min="0.05" max="1" step="0.05" value={topP} onChange={(e) => setNum("topP", e.target.value, 1, false)} />
        </div>
        <div className="srow col">
          <div className="kv"><span>SỐ TIN NHẮN NGỮ CẢNH</span><b>{contextLimit}</b></div>
          <input className="range" type="range" min="2" max="100" step="1" value={contextLimit} onChange={(e) => setNum("contextLimit", e.target.value, 20, true)} />
        </div>
      </div>
      <div className="page-foot"><button className="btn btn-primary btn-lg" onClick={save}><IconCheck size={14} />LƯU</button></div>
    </div>
  );
}

function DataPage({ activeConvId, ask, bridge, dataInfo, refreshDataInfo, onImportClick }) {
  const convId = activeConvId || "";
  const refreshLater = () => { if (refreshDataInfo) setTimeout(refreshDataInfo, 400); };
  const exp = (fmt) => bridge && bridge.exportConversation(convId, fmt);
  const clearThis = async () => {
    if (!convId) return;
    const ok = await ask({ title: "XOÁ TIN NHẮN HỘI THOẠI NÀY?", message: "Toàn bộ tin nhắn trong hội thoại đang mở sẽ bị xoá. Không thể hoàn tác.", danger: true, okText: "XOÁ" });
    if (ok && bridge) { bridge.clearConversationMessages(convId); refreshLater(); }
  };
  const clearAll = async () => {
    const ok = await ask({ title: "XOÁ TOÀN BỘ LỊCH SỬ?", message: "Mọi hội thoại và tin nhắn sẽ bị xoá vĩnh viễn. Không thể hoàn tác.", danger: true, okText: "XOÁ TẤT CẢ" });
    if (ok && bridge) { bridge.clearAllHistory(); refreshLater(); }
  };
  return (
    <div className="s-page">
      <PageHead title="LƯU TRỮ & DỮ LIỆU" />
      <div className="card">
        <div className="srow">
          <div className="row-flex" style={{ flexWrap: "nowrap", minWidth: 0 }}>
            <IconDatabase size={20} style={{ color: "var(--color-accent)", flexShrink: 0 }} />
            <div className="grow">
              <div className="t">SQLITE DATABASE</div>
              <div className="tiny mono keep-case truncate" title={dataInfo.db_path || ""}>{dataInfo.db_path || "…"}</div>
            </div>
          </div>
          <div className="row-flex" style={{ flexShrink: 0 }}>
            <span className="badge neutral">{fmtBytes(Number(dataInfo.db_size) || 0)} · {dataInfo.conversations || 0} HỘI THOẠI</span>
            <button className="btn btn-sm" disabled={!dataInfo.db_path || !bridge} onClick={() => bridge && dataInfo.db_path && bridge.openPath(dataInfo.db_path)}><IconFolder size={13} />MỞ</button>
          </div>
        </div>
      </div>
      <div className="group">
        <div className="group-title">XUẤT HỘI THOẠI ĐANG MỞ</div>
        <div className="row-flex">
          <button className="btn btn-lg grow" disabled={!convId} onClick={() => exp("md")}><IconDownload size={14} />MARKDOWN (.MD)</button>
          <button className="btn btn-lg grow" disabled={!convId} onClick={() => exp("json")}><IconDownload size={14} />JSON (.JSON)</button>
          <button className="btn btn-lg grow" disabled={!convId} onClick={() => exp("txt")}><IconDownload size={14} />PLAIN TEXT (.TXT)</button>
        </div>
        <div className="tiny keep-case" style={{ marginTop: 8, overflowWrap: "anywhere" }}>Tệp được lưu vào {dataInfo.export_dir || "Downloads\\NexusAI"}</div>
      </div>
      <div className="group">
        <div className="group-title">SAO LƯU & NHẬP</div>
        <div className="row-flex">
          <button className="btn btn-lg grow" onClick={() => { if (bridge) { bridge.backupDatabase(); refreshLater(); } }}><IconDatabase size={14} />SAO LƯU DATABASE</button>
          <button className="btn btn-lg grow" onClick={onImportClick}><IconUpload size={14} />NHẬP HỘI THOẠI (.JSON)</button>
        </div>
      </div>
      <div className="group">
        <div className="group-title">VÙNG NGUY HIỂM</div>
        <div className="row-flex">
          <button className="btn btn-lg btn-danger" disabled={!convId} onClick={clearThis}><IconTrash size={14} />XOÁ TIN NHẮN HỘI THOẠI NÀY</button>
          <button className="btn btn-lg btn-danger" onClick={clearAll}><IconTrash size={14} />XOÁ TOÀN BỘ LỊCH SỬ</button>
        </div>
      </div>
    </div>
  );
}

function AboutPage({ bridge }) {
  return (
    <div className="s-page">
      <PageHead title="GIỚI THIỆU" />
      <div className="card about-card">
        <div className="about-top">
          <div className="bot-mark app-logo"><img src="app-icon-48.png" srcSet="app-icon-48.png 1x, app-icon-128.png 2x" alt="" /></div>
          <div>
            <div style={{ fontSize: 17, fontWeight: 700 }}>NEXUS AI</div>
            <div className="tiny">PHIÊN BẢN 1.0.0 · WINDOWS</div>
          </div>
        </div>
        <div className="about-line">
          <b>TÁC GIẢ:</b><span>PHẠM HỮU TIẾN</span>
          <button className="tg" onClick={() => bridge && bridge.openExternal(TELEGRAM_URL)} title={TELEGRAM_URL}>
            <IconSend size={13} />TELEGRAM<IconExternal size={12} />
          </button>
        </div>
        <div className="about-line"><b>BÀI TẬP CUỐI KHÓA:</b><span>QT DESIGNER</span></div>
      </div>
    </div>
  );
}
