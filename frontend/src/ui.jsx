/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
function Switch({ checked, onChange, disabled, label }) {
  return (
    <button type="button" role="switch" aria-checked={checked ? "true" : "false"} aria-label={label}
      className="switch" disabled={disabled} onClick={() => !disabled && onChange && onChange(!checked)} />
  );
}

function Segmented({ value, options, onChange }) {
  return (
    <div className="seg" role="group">
      {options.map((o) => (
        <button key={o.id} type="button" aria-pressed={value === o.id ? "true" : "false"} onClick={() => onChange(o.id)}>
          {o.icon}<span>{o.label}</span>
        </button>
      ))}
    </div>
  );
}

function Dialog({ dlg, onClose }) {
  const [val, setVal] = useState(dlg.defaultValue || "");
  const cancelRef = useRef(null);
  const okRef = useRef(null);
  const inputRef = useRef(null);
  useEffect(() => {
    if (dlg.input) { setTimeout(() => inputRef.current && inputRef.current.select(), 30); }

    else if (dlg.danger) { cancelRef.current && cancelRef.current.focus(); }
    else { okRef.current && okRef.current.focus(); }
  }, []);
  const ok = () => {
    if (dlg.input && !val.trim()) return;
    onClose(dlg.input ? val.trim() : true);
  };
  return (
    <div className="scrim" style={{ zIndex: 1500 }} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(null); }}
      onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(null); } }}>
      <div className="modal dialog" role="dialog" aria-modal="true" aria-label={dlg.title || undefined}>
        <div className="row-flex" style={{ gap: 12, alignItems: "flex-start", flexWrap: "nowrap" }}>
          {!dlg.input && (
            <div className={"dialog-icon" + (dlg.danger ? "" : " info")}>
              {dlg.danger ? <IconTrash size={18} /> : <IconInfo size={18} />}
            </div>
          )}
          <div className="grow" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <h3>{dlg.title}</h3>
            {dlg.message && <p>{dlg.message}</p>}
          </div>
        </div>
        {dlg.input && (
          <input ref={inputRef} className="field" value={val} placeholder={dlg.placeholder || ""} maxLength={120}
            onChange={(e) => setVal(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing) { e.preventDefault(); ok(); } }} />
        )}
        <div className="actions">
          {!dlg.alert && <button ref={cancelRef} className="btn" onClick={() => onClose(null)}>{dlg.cancelText || "HUỶ"}</button>}
          <button ref={okRef} className={"btn " + (dlg.danger ? "btn-danger-solid" : "btn-primary")} onClick={ok}
            disabled={dlg.input && !val.trim()}>
            {dlg.okText || "ĐỒNG Ý"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Toasts({ items, onDismiss }) {
  return (
    <div className="toasts" role="status" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={"toast " + (t.kind || "info") + (t.leaving ? " out" : "")}>
          <span className="ti">
            {t.kind === "error" ? <IconAlert size={16} /> : t.kind === "success" ? <IconCheck size={16} /> : <IconInfo size={16} />}
          </span>
          <span className="tmsg">{t.text}</span>
          {t.action && <button className="tact" onClick={() => { t.action.run(); onDismiss(t.id); }}>{t.action.label}</button>}
          <button className="icon-btn sm tx" aria-label="Đóng" onClick={() => onDismiss(t.id)}><IconX size={14} /></button>
        </div>
      ))}
    </div>
  );
}

function Popover({ anchor, onClose, children, className = "", width, up = false }) {
  const ref = useRef(null);
  const [pos, setPos] = useState({ left: -9999, top: -9999 });
  useEffect(() => {
    const el = ref.current;
    if (!el || !anchor) return;
    const w = el.offsetWidth, h = el.offsetHeight;
    let left = anchor.x, top = up ? anchor.y - h - 8 : anchor.y;
    if (left + w > window.innerWidth - 8) left = window.innerWidth - w - 8;
    if (top + h > window.innerHeight - 8) top = Math.max(8, anchor.y - h - 4);
    if (top < 8) top = 8;
    if (top + h > window.innerHeight - 8) top = Math.max(8, window.innerHeight - h - 8);
    setPos({ left: Math.max(8, left), top });
  }, [anchor && anchor.x, anchor && anchor.y]);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const onResize = () => closeRef.current && closeRef.current();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  useEffect(() => {
    const down = (e) => { if (ref.current && !ref.current.contains(e.target)) closeRef.current(); };
    const key = (e) => { if (e.key === "Escape") closeRef.current(); };
    const t = setTimeout(() => window.addEventListener("mousedown", down), 0);
    window.addEventListener("keydown", key);
    return () => { clearTimeout(t); window.removeEventListener("mousedown", down); window.removeEventListener("keydown", key); };
  }, []);
  return (
    <div ref={ref} className={"pop " + (up ? "up " : "") + className} style={{ left: pos.left, top: pos.top, width }}
      onContextMenu={(e) => e.preventDefault()}>
      {children}
    </div>
  );
}

function mdInline(text, keyBase, onLink) {
  const out = [];

  const re = /(`[^`\n]+`)|(\*\*(?=\S)(?:(?!\*\*).)+?\*\*|__(?=\S)(?:(?!__).)+?__)|((?<![\w*])\*(?=\S)[^*\n]+?\*(?![\w*])|(?<![\w_])_(?=\S)[^_\n]+?_(?![\w_]))|(\[[^\]\n]+\]\((https?:\/\/[^)\s]+)\))|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])|(~~(?=\S)[^~\n]+?~~)/g;
  let last = 0, m, i = 0;
  const push = (s) => { if (s) out.push(s.replace(/\*\*|__/g, "")); };
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) push(text.slice(last, m.index));
    const k = keyBase + "_" + (i++);
    const tok = m[0];
    if (m[1]) out.push(<code key={k}>{tok.slice(1, -1)}</code>);
    else if (m[2]) out.push(<strong key={k}>{mdInline(tok.slice(2, -2), k, onLink)}</strong>);
    else if (m[3]) out.push(<em key={k}>{mdInline(tok.slice(1, -1), k, onLink)}</em>);
    else if (m[7]) out.push(<s key={k}>{tok.slice(2, -2)}</s>);
    else if (m[4]) {
      const label = tok.slice(1, tok.indexOf("]("));
      const url = m[5];
      out.push(<a key={k} href={url} onClick={(e) => { e.preventDefault(); onLink && onLink(url); }} title={url}>{label}</a>);
    } else if (m[6]) {
      out.push(<a key={k} href={tok} onClick={(e) => { e.preventDefault(); onLink && onLink(tok); }}>{tok}</a>);
    }
    last = m.index + tok.length;
  }
  if (last < text.length) push(text.slice(last));
  return out;
}

let _openViewer = null;
function ViewerHost() {
  const [v, setV] = useState(null);
  useEffect(() => { _openViewer = setV; return () => { _openViewer = null; }; }, []);
  useEffect(() => {
    if (!v) return;
    const k = (e) => { if (e.key === "Escape") { e.stopPropagation(); setV(null); } };
    window.addEventListener("keydown", k, true);
    return () => window.removeEventListener("keydown", k, true);
  }, [v]);
  if (!v) return null;
  return (
    <div className="scrim" style={{ zIndex: 1590 }} onMouseDown={(e) => { if (e.target === e.currentTarget) setV(null); }}>
      <div className="viewer">
        <div className="viewer-head">
          <span className="grow truncate">{v.title}</span>
          {v.code != null && <button className="btn btn-sm" onClick={() => v.onCopy && v.onCopy(v.code)}><IconCopy size={13} />SAO CHÉP</button>}
          {v.code != null && <button className="btn btn-sm" onClick={() => downloadText(v.code, v.filename || "code.txt")}><IconDownload size={13} />TẢI VỀ</button>}
          <button className="icon-btn" onClick={() => setV(null)} aria-label="Đóng"><IconX size={16} /></button>
        </div>
        <div className="viewer-body">{v.code != null ? <pre>{v.code}</pre> : <img src={v.src} alt={v.title || ""} />}</div>
      </div>
    </div>
  );
}

function downloadText(text, filename) {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

const LANG_EXT = { python: "py", py: "py", javascript: "js", js: "js", typescript: "ts", ts: "ts", jsx: "jsx", tsx: "tsx", json: "json", html: "html", css: "css",
  bash: "sh", sh: "sh", shell: "sh", powershell: "ps1", ps1: "ps1", sql: "sql", java: "java", c: "c", cpp: "cpp", cs: "cs", go: "go", rust: "rs", yaml: "yml", yml: "yml", xml: "xml", md: "md", markdown: "md" };

function CodeBlock({ lang, code, onCopy }) {
  const [done, setDone] = useState(false);
  if ((lang || "").toLowerCase() === "chart") return <InlineChart spec={code} />;
  const name = "code." + (LANG_EXT[(lang || "").toLowerCase()] || "txt");
  return (
    <div className="code">
      <div className="code-head">
        <span>{lang || "code"}</span>
        <span className="acts">
          <button onClick={() => { onCopy(code); setDone(true); setTimeout(() => setDone(false), 1500); }} title="Sao chép">
            {done ? <IconCheck size={13} /> : <IconCopy size={13} />}{done ? "ĐÃ CHÉP" : "SAO CHÉP"}
          </button>
          <button onClick={() => downloadText(code, name)} title={"Tải về " + name}><IconDownload size={13} /></button>
          <button onClick={() => _openViewer && _openViewer({ title: (lang || "code").toUpperCase(), code, filename: name, onCopy })} title="Phóng to"><IconExpand size={13} /></button>
        </span>
      </div>
      <pre><code>{code}</code></pre>
    </div>
  );
}

function InlineChart({ spec }) {
  let s = null;
  try { s = JSON.parse(spec); } catch (e) {}
  if (!s || !Array.isArray(s.values) || !s.values.length) return <div className="code"><pre><code>{spec}</code></pre></div>;
  const labels = Array.isArray(s.labels) ? s.values.map((_, i) => (s.labels[i] != null ? s.labels[i] : String(i + 1))) : s.values.map((_, i) => String(i + 1));
  const vals = s.values.map((v) => Math.max(0, Number(v) || 0));
  const max = Math.max(...vals, 0) || 1;
  const W = 520, H = 200, padL = 8, padB = 22, n = vals.length, gap = 8;
  const bw = Math.max(4, (W - padL - gap * (n - 1)) / n);
  const line = s.type === "line";
  const pts = vals.map((v, i) => [padL + i * (bw + gap) + bw / 2, H - padB - (v / max) * (H - padB - 12)]);
  return (
    <div className="chart">
      <div className="chart-head"><span>{s.title || "Biểu đồ"}</span>
        <button className="st-copy" onClick={() => downloadText(labels.map((l, i) => `${l},${vals[i]}`).join("\n"), (s.title || "chart") + ".csv")}><IconDownload size={12} />CSV</button>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`}>
        <line x1="0" x2={W} y1={H - padB} y2={H - padB} stroke="var(--color-hairline)" />
        {line ? (
          <React.Fragment>
            <polyline fill="none" stroke="var(--color-accent)" strokeWidth="2.5" points={pts.map((p) => p.join(",")).join(" ")} />
            {pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r="3.5" fill="var(--color-accent)"><title>{labels[i]}: {vals[i]}</title></circle>)}
          </React.Fragment>
        ) : vals.map((v, i) => {
          const h = (v / max) * (H - padB - 12);
          return <rect key={i} className="bar" x={padL + i * (bw + gap)} y={H - padB - h} width={bw} height={h} rx="4" fill="var(--color-accent)"><title>{labels[i]}: {v}</title></rect>;
        })}
        {labels.map((l, i) => <text key={i} x={padL + i * (bw + gap) + bw / 2} y={H - 6} textAnchor="middle">{String(l).slice(0, 10)}</text>)}
      </svg>
    </div>
  );
}

const TOOL_MARK = "\u2063NXTOOL";

function fmtDuration(value) {
  const total = Math.max(0, Number(value) || 0);
  if (total < 60) return `${total.toFixed(1)} GIÂY`;
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const parts = [];
  if (hours) parts.push(`${hours} GIỜ`);
  if (minutes) parts.push(`${minutes} PHÚT`);
  if (seconds >= 0.05 || !parts.length) parts.push(`${seconds.toFixed(hours ? 0 : 1)} GIÂY`);
  return parts.join(" ");
}

const TOOL_RE = /\u2063?NXTOOL(\{[\s\S]*?\})\u2063?NXTOOL/g;

function splitTools(text) {
  const out = [];
  let last = 0, m;
  const s = text || "";
  TOOL_RE.lastIndex = 0;
  while ((m = TOOL_RE.exec(s)) !== null) {
    if (m.index > last && s.slice(last, m.index).trim()) out.push({ text: s.slice(last, m.index) });
    try { out.push({ tool: JSON.parse(m[1]) }); } catch (e) {}
    last = m.index + m[0].length;
  }
  if (s.slice(last).trim()) out.push({ text: s.slice(last) });
  return out;
}

const TOOL_VERB = {
  run_command: "Đã chạy", read_file: "Đã đọc", write_file: "Đã ghi", list_dir: "Đã xem thư mục",
  web_search: "Đã tìm kiếm", fetch_url: "Đã đọc trang", schedule_task: "Đã đặt lịch", list_schedules: "Đã xem lịch", cancel_schedule: "Đã huỷ lịch"
};
const TOOL_VERB_LIVE = {
  run_command: "Đang chạy", read_file: "Đang đọc", write_file: "Đang ghi", list_dir: "Đang xem thư mục",
  web_search: "Đang tìm kiếm", fetch_url: "Đang đọc trang", schedule_task: "Đang đặt lịch", list_schedules: "Đang xem lịch", cancel_schedule: "Đang huỷ lịch"
};
const TOOL_ICON = { run_command: IconTerminal, web_search: IconGlobe, fetch_url: IconGlobe, schedule_task: IconClock, list_schedules: IconClock, cancel_schedule: IconClock, list_dir: IconFolder };

function CopyMini({ text, onCopy, copied, label, notice }) {
  return <button type="button" className="st-copy" title={label} aria-label={label} onClick={(e) => { e.preventDefault(); onCopy(text, notice); }}>{copied === text ? <IconCheck size={12} /> : <IconCopy size={12} />}</button>;
}

function ToolStep({ t, onCopy, onApprove, copied }) {
  const pending = t.phase === "pending", running = t.phase === "running", denied = t.phase === "denied";
  const failed = denied || (t.phase === "done" && t.exit_code != null && t.exit_code !== 0);
  const live = pending || running;
  const Icon = TOOL_ICON[t.name] || IconFile;
  const verb = (live ? (pending ? "CHỜ DUYỆT" : TOOL_VERB_LIVE[t.name] || "ĐANG CHẠY") : denied ? "ĐÃ TỪ CHỐI" : (TOOL_VERB[t.name] || "ĐÃ CHẠY")).toUpperCase();
  const status = pending ? "CHỜ BẠN CHO PHÉP" : running ? "ĐANG CHẠY…" : denied ? "BẠN ĐÃ TỪ CHỐI" : failed ? `LỖI (EXIT ${t.exit_code})` : "ĐÃ CHẠY XONG" + (t.duration ? ` · ${fmtDuration(t.duration)}` : "");
  return (
    <details className={"step" + (failed ? " failed" : "")} open={pending || undefined}>
      <summary>
        <span className={"st-ico" + (!live && !failed ? " ok" : "")}>
          {running ? <span className="wdots"><i /><i /><i /></span> : pending ? <IconAlert size={13} style={{ color: "var(--color-warning)" }} /> : failed ? <IconX size={13} /> : <IconCheck size={13} />}
        </span>
        <Icon size={13} style={{ opacity: 0.7, flexShrink: 0 }} />
        <span className="st-verb">{verb}</span>
        <span className="st-arg" title={t.command}>{t.command}</span>
        <IconChevronRight size={13} className="st-chev" />
      </summary>
      <div className="st-body">
        <div className={"st-status" + (failed ? " bad" : "")}>{status}</div>
        <div>
          <div className="st-label"><span>{t.name === "run_command" ? "LỆNH" : "ĐẦU VÀO"} · {t.label}</span><CopyMini text={t.command || ""} onCopy={onCopy} copied={copied} label="CHÉP ĐẦU VÀO" notice="ĐẦU VÀO" /></div>
          <pre className="st-pre">{t.command}</pre>
        </div>
        {pending ? (
          <div className="approve" style={{ borderRadius: 10 }}>
            <div className="approve-q"><IconAlert size={15} />LỆNH NÀY CÓ THỂ THAY ĐỔI MÁY CỦA BẠN. CHO PHÉP CHẠY?</div>
            <div className="row-flex">
              <button className="btn btn-primary" onClick={() => onApprove && onApprove(true)}><IconCheck size={13} />CHO PHÉP</button>
              <button className="btn btn-danger" onClick={() => onApprove && onApprove(false)}><IconX size={13} />TỪ CHỐI</button>
            </div>
          </div>
        ) : (
          <div>
            <div className="st-label"><span>KẾT QUẢ</span>{t.output ? <CopyMini text={t.output} onCopy={onCopy} copied={copied} label="CHÉP KẾT QUẢ" notice="KẾT QUẢ" /> : null}</div>
            {running ? <div className="tiny">ĐANG CHỜ KẾT QUẢ…</div> : <pre className="st-pre out">{t.output || "(KHÔNG CÓ ĐẦU RA)"}</pre>}
          </div>
        )}
      </div>
    </details>
  );
}

function ToolSteps({ tools, onCopy, copied, onApprove }) {
  const anyLive = tools.some((t) => t.phase === "pending" || t.phase === "running");
  const [open, setOpen] = useState(true);
  const show = open || anyLive;
  return (
    <div className="steps">
      {tools.length > 1 && (
        <button className="steps-head" aria-expanded={show ? "true" : "false"} onClick={() => setOpen(!open)}>
          <IconChevronDown size={12} className="chev" />{tools.length} BƯỚC ĐÃ THỰC HIỆN
        </button>
      )}
      {show && tools.map((t, i) => <ToolStep key={t.id || i} t={t} onCopy={onCopy} copied={copied} onApprove={onApprove ? (ok) => onApprove(t, ok) : null} />)}
    </div>
  );
}

const RichContent = React.memo(function RichContent({ text, onLink, onCopy, copied, liveTools, onApprove }) {
  const segs = splitTools(text);

  const groups = [];
  segs.forEach((s) => {
    const last = groups[groups.length - 1];
    if (s.tool && last && last.tools) last.tools.push(s.tool);
    else if (s.tool) groups.push({ tools: [s.tool] });
    else groups.push(s);
  });
  if (liveTools && liveTools.length) {
    const last = groups[groups.length - 1];
    if (last && last.tools) last.tools.push(...liveTools.map((t) => ({ ...t, live: true })));
    else groups.push({ tools: liveTools.map((t) => ({ ...t, live: true })) });
  }
  return (
    <React.Fragment>
      {groups.map((g, i) => g.tools
        ? <ToolSteps key={"g" + i} tools={g.tools} onCopy={onCopy} copied={copied} onApprove={onApprove} />
        : <Markdown key={"m" + i} text={g.text} onLink={onLink} onCopy={onCopy} />)}
    </React.Fragment>
  );
});

function isFormatted(text) {
  return /NXTOOL\{/.test(text || "") || /(^|\n)\s*(```|#{1,4}\s|[-*+]\s|\d+[.)]\s|\|.*\||!\[)/.test(text || "");
}

const Markdown = React.memo(function Markdown({ text, onLink, onCopy }) {
  const clean = (text || "").replace(/<tool\s+name\s*=\s*"[^"]*"[^>]*>[\s\S]*?<\/tool>/gi, "").replace(/<tool\s+name\s*=\s*"[^"]*"[^>]*>[\s\S]*$/i, "");
  const lines = clean.replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let i = 0, key = 0;
  const isTableSep = (s) => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/.test(s);
  const cells = (s) => s.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  while (i < lines.length) {
    const line = lines[i];
    const fence = line.match(/^\s*```\s*([\w+#.-]*)\s*$/);
    if (fence) {
      const buf = []; i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) { buf.push(lines[i]); i++; }
      i++;
      blocks.push(<CodeBlock key={key++} lang={fence[1]} code={buf.join("\n")} onCopy={onCopy} />);
      continue;
    }
    const img = line.match(/^\s*!\[([^\]]*)\]\(((?:https?:|data:image\/)[^)\s]+)\)\s*$/);
    if (img) {
      const src = img[2], alt = img[1];
      blocks.push(<img key={key++} src={src} alt={alt} title="Bấm để phóng to" onClick={() => _openViewer && _openViewer({ title: alt || "ẢNH", src })} />);
      i++; continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) { const T = "h" + h[1].length; blocks.push(React.createElement(T, { key: key++ }, mdInline(h[2], "h" + key, onLink))); i++; continue; }
    if (/^\s*([-*_])\s*\1\s*\1[\s\1]*$/.test(line)) { blocks.push(<hr key={key++} />); i++; continue; }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = cells(line); i += 2; const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(cells(lines[i])); i++; }
      blocks.push(
        <table key={key++}><thead><tr>{head.map((c, j) => <th key={j}>{mdInline(c, "th" + j, onLink)}</th>)}</tr></thead>
          <tbody>{rows.map((r, ri) => <tr key={ri}>{r.map((c, j) => <td key={j}>{mdInline(c, "td" + ri + j, onLink)}</td>)}</tr>)}</tbody></table>
      );
      continue;
    }
    if (/^\s*>\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) { buf.push(lines[i].replace(/^\s*>\s?/, "")); i++; }
      blocks.push(<blockquote key={key++}>{mdInline(buf.join(" "), "q" + key, onLink)}</blockquote>);
      continue;
    }
    const ul = /^\s*[-*+]\s+/, ol = /^\s*\d+[.)]\s+/;
    if (ul.test(line) || ol.test(line)) {
      const ordered = ol.test(line); const re = ordered ? ol : ul; const items = [];
      while (i < lines.length && re.test(lines[i])) {
        let it = lines[i].replace(re, ""); i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !ul.test(lines[i]) && !ol.test(lines[i])) { it += " " + lines[i].trim(); i++; }
        items.push(it);
      }
      const L = ordered ? "ol" : "ul";
      blocks.push(React.createElement(L, { key: key++ }, items.map((it, j) => <li key={j}>{mdInline(it, "li" + key + j, onLink)}</li>)));
      continue;
    }
    if (!line.trim()) { i++; continue; }
    const buf = [line]; i++;
    while (i < lines.length && lines[i].trim() && !/^\s*(```|#{1,4}\s|>|[-*+]\s|\d+[.)]\s)/.test(lines[i]) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) { buf.push(lines[i]); i++; }
    const parts = [];
    buf.forEach((b, j) => { if (j) parts.push(<br key={"br" + j} />); parts.push(...mdInline(b, "p" + key + "_" + j, onLink)); });
    blocks.push(<p key={key++}>{parts}</p>);
  }
  return <div className="md">{blocks}</div>;
});

function fmtTime(iso) {
  if (!iso) return "";
  try { return new Date(iso).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" }); } catch (e) { return ""; }
}

function fmtWhen(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso), now = new Date();
    if (d.toDateString() === now.toDateString()) return fmtTime(iso);
    const diff = (now - d) / 86400000;
    if (diff < 7) return ["CN", "T2", "T3", "T4", "T5", "T6", "T7"][d.getDay()];
    return d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
  } catch (e) { return ""; }
}

function fmtBytes(n) {
  if (!n) return "0 B";
  const u = ["B", "KB", "MB", "GB"]; let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return (i ? n.toFixed(1) : n) + " " + u[i];
}

function compressImage(file, maxW, maxH, quality, done) {
  const reader = new FileReader();
  reader.onload = (e) => {
    const img = new Image();
    img.onload = () => {
      let w = img.width, h = img.height;
      if (w > maxW) { h = Math.round(h * maxW / w); w = maxW; }
      if (h > maxH) { w = Math.round(w * maxH / h); h = maxH; }
      const c = document.createElement("canvas"); c.width = w; c.height = h;
      c.getContext("2d").drawImage(img, 0, 0, w, h);
      done(c.toDataURL("image/jpeg", quality || 0.85));
    };
    img.onerror = () => done("");
    img.src = e.target.result;
  };
  reader.onerror = () => done("");
  reader.readAsDataURL(file);
}

const VIDEO_STORE = { thumbs: {}, requested: {}, subs: new Set() };
function videoKey(f) {
  const d = f.data || "";
  return (f.name || "") + "|" + (f.size || 0) + "|" + d.length + "|" + d.slice(-16);
}
function videoStoreSet(key, url, dur) {
  VIDEO_STORE.thumbs[key] = { url, dur, failed: !url };
  VIDEO_STORE.subs.forEach((fn) => fn());
}
function fmtClock(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(r).padStart(2, "0");
}
function useVideoThumb(f) {
  const key = videoKey(f);
  const [, force] = useState(0);
  useEffect(() => {
    const fn = () => force((x) => x + 1);
    VIDEO_STORE.subs.add(fn);
    if (!VIDEO_STORE.requested[key] && f.data) {
      if (window.pyBridge) { VIDEO_STORE.requested[key] = true; window.pyBridge.registerVideo(key, f.name || "video.mp4", f.data); }
      else VIDEO_STORE.thumbs[key] = { url: "", dur: 0, failed: true };
    }
    return () => VIDEO_STORE.subs.delete(fn);
  }, [key]);
  return { key, info: VIDEO_STORE.thumbs[key] };
}
function playVideoFile(f) {
  const key = videoKey(f);
  if (!window.pyBridge) return;
  if (!VIDEO_STORE.requested[key] && f.data) { VIDEO_STORE.requested[key] = true; window.pyBridge.registerVideo(key, f.name || "video.mp4", f.data); }
  window.pyBridge.playVideo(key, f.name || "Video");
}
function VideoThumb({ file }) {
  const { info } = useVideoThumb(file);
  return (
    <div className="vthumb">
      {info && info.url ? <img src={info.url} alt="" draggable="false" /> : <div className="vthumb-ph">{info && info.failed ? <IconFilm size={22} /> : <span className="spinner" />}</div>}
      <span className="vplay"><IconPlay size={13} /></span>
      {info && info.dur > 0 && <span className="vdur">{fmtClock(info.dur)}</span>}
    </div>
  );
}

function AttachmentEditor({ files, onRemove, onAdd, onReplace, onOpen }) {
  return (
    <div className="att-editor">
      {files.length === 0 && <div className="att-empty">CHƯA CÓ TỆP ĐÍNH KÈM</div>}
      {files.map((fl, i) => (
        <div className="att-item" key={(fl.name || "") + "|" + (fl.size || 0) + "|" + i}>
          <button type="button" className="att-thumb" title={fl.kind === "image" || fl.kind === "video" ? "Xem" : fl.name} onClick={() => (fl.kind === "image" || fl.kind === "video") && onOpen && onOpen(fl)}>
            {fl.kind === "image" ? <img src={fl.previewUrl || fl.data} alt="" /> : fl.kind === "video" ? <VideoThumb file={fl} /> : <IconFile size={20} />}
          </button>
          <div className="att-info"><span title={fl.name}>{fl.name}</span><small>{fmtBytes(fl.size)}</small></div>
          <label className="att-btn" title="Thay bằng tệp khác"><IconRefresh size={13} /><input type="file" onChange={(e) => { onReplace(fl, i, e.target.files); e.target.value = ""; }} /></label>
          <button type="button" className="att-btn danger" title="Xoá tệp" onClick={() => onRemove(fl, i)}><IconTrash size={13} /></button>
        </div>
      ))}
      <label className="att-add"><IconPlus size={13} />THÊM TỆP<input type="file" multiple onChange={(e) => { onAdd(e.target.files); e.target.value = ""; }} /></label>
    </div>
  );
}

function MsgAttachments({ files, onOpen }) {
  return (
    <div className="msg-atts">
      {files.map((f, i) => {
        const key = (f.name || "") + "|" + i;
        if (f.kind === "image") return <button type="button" key={key} className="msg-att img" onClick={() => onOpen && onOpen(f)} title={f.name}><img src={f.data} alt={f.name} /></button>;
        if (f.kind === "video") return <button type="button" key={key} className="msg-att vid" onClick={() => onOpen && onOpen(f)} title={f.name}><VideoThumb file={f} /></button>;
        return <span key={key} className="attach-pill" title={f.name}><IconPaperclip size={12} /><span>{f.name}</span></span>;
      })}
    </div>
  );
}
