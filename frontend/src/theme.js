/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
const SKIN_KEYS = Object.keys(NEXUS_SKINS);
const SKINS = {};
SKIN_KEYS.forEach((k) => {
  const t = NEXUS_SKINS[k].tokens || {};
  SKINS[k] = {
    name: NEXUS_SKINS[k].name || k,
    isDark: t["code-color-scheme"] === "dark",
    app: t["color-app"], panel: t["color-panel"], card: t["color-card"], accent: t["color-accent"],
    ink: t["color-ink"], hairline: t["color-hairline"], bubbleUser: t["color-bubble-user"], raisedHover: t["color-raised-hover"],
    raised: t["color-raised"], inset: t["color-inset"], ink2: t["color-ink-secondary"]
  };
});

const FONT_GROUPS = [
  { id: "default", label: "MẶC ĐỊNH" },
  { id: "sans", label: "KHÔNG CHÂN" },
  { id: "serif", label: "CÓ CHÂN" },
  { id: "display", label: "TIÊU ĐỀ & NỔI BẬT" },
  { id: "hand", label: "VIẾT TAY & BAY BỔNG" },
  { id: "mono", label: "ĐƠN CÁCH (CODE)" }
];

const FONTS = {
  skin: { label: "Theo chủ đề", stack: "var(--font-sans)", group: "default" },

  system: { label: "Segoe UI", stack: '"Segoe UI", sans-serif', group: "sans" },
  inter: { label: "Inter", stack: '"Inter", "Segoe UI", sans-serif', group: "sans" },
  roboto: { label: "Roboto", stack: '"Roboto", "Segoe UI", sans-serif', group: "sans" },
  beVietnam: { label: "Be Vietnam Pro", stack: '"Be Vietnam Pro", "Segoe UI", sans-serif', group: "sans" },
  jakarta: { label: "Plus Jakarta Sans", stack: '"Plus Jakarta Sans", "Segoe UI", sans-serif', group: "sans" },
  montserrat: { label: "Montserrat", stack: '"Montserrat", "Segoe UI", sans-serif', group: "sans" },
  openSans: { label: "Open Sans", stack: '"Open Sans", "Segoe UI", sans-serif', group: "sans" },
  nunito: { label: "Nunito", stack: '"Nunito", "Segoe UI", sans-serif', group: "sans" },
  lexend: { label: "Lexend", stack: '"Lexend", "Segoe UI", sans-serif', group: "sans" },
  manrope: { label: "Manrope", stack: '"Manrope", "Segoe UI", sans-serif', group: "sans" },
  barlow: { label: "Barlow", stack: '"Barlow", "Segoe UI", sans-serif', group: "sans" },
  josefin: { label: "Josefin Sans", stack: '"Josefin Sans", "Segoe UI", sans-serif', group: "sans" },
  quicksand: { label: "Quicksand", stack: '"Quicksand", "Segoe UI", sans-serif', group: "sans" },
  comfortaa: { label: "Comfortaa", stack: '"Comfortaa", "Segoe UI", sans-serif', group: "sans" },
  baloo: { label: "Baloo 2", stack: '"Baloo 2", "Segoe UI", sans-serif', group: "sans" },
  spaceGrotesk: { label: "Space Grotesk", stack: '"Space Grotesk", "Segoe UI", sans-serif', group: "sans" },
  plex: { label: "IBM Plex Sans", stack: '"IBM Plex Sans", "Segoe UI", sans-serif', group: "sans" },
  arial: { label: "Arial", stack: 'Arial, sans-serif', group: "sans" },
  verdana: { label: "Verdana", stack: 'Verdana, sans-serif', group: "sans" },
  tahoma: { label: "Tahoma", stack: 'Tahoma, sans-serif', group: "sans" },
  trebuchet: { label: "Trebuchet MS", stack: '"Trebuchet MS", sans-serif', group: "sans" },
  calibri: { label: "Calibri", stack: 'Calibri, sans-serif', group: "sans" },
  candara: { label: "Candara", stack: 'Candara, sans-serif', group: "sans" },
  corbel: { label: "Corbel", stack: 'Corbel, sans-serif', group: "sans" },
  franklin: { label: "Franklin Gothic", stack: '"Franklin Gothic Medium", sans-serif', group: "sans" },

  lora: { label: "Lora", stack: '"Lora", Georgia, serif', group: "serif" },
  merriweather: { label: "Merriweather", stack: '"Merriweather", Georgia, serif', group: "serif" },
  playfair: { label: "Playfair Display", stack: '"Playfair Display", Georgia, serif', group: "serif" },
  robotoSlab: { label: "Roboto Slab", stack: '"Roboto Slab", Georgia, serif', group: "serif" },
  bitter: { label: "Bitter", stack: '"Bitter", Georgia, serif', group: "serif" },
  georgia: { label: "Georgia", stack: 'Georgia, serif', group: "serif" },
  cambria: { label: "Cambria", stack: 'Cambria, serif', group: "serif" },
  constantia: { label: "Constantia", stack: 'Constantia, serif', group: "serif" },
  palatino: { label: "Palatino Linotype", stack: '"Palatino Linotype", serif', group: "serif" },
  times: { label: "Times New Roman", stack: '"Times New Roman", serif', group: "serif" },

  oswald: { label: "Oswald", stack: '"Oswald", Impact, sans-serif', group: "display" },
  impact: { label: "Impact", stack: 'Impact, fantasy', group: "display" },
  lobster: { label: "Lobster", stack: '"Lobster", cursive', group: "display" },

  dancing: { label: "Dancing Script", stack: '"Dancing Script", cursive', group: "hand" },
  pacifico: { label: "Pacifico", stack: '"Pacifico", cursive', group: "hand" },
  patrick: { label: "Patrick Hand", stack: '"Patrick Hand", cursive', group: "hand" },
  comic: { label: "Comic Sans MS", stack: '"Comic Sans MS", cursive', group: "hand" },

  jetbrains: { label: "JetBrains Mono", stack: '"JetBrains Mono", Consolas, monospace', group: "mono" },
  firaCode: { label: "Fira Code", stack: '"Fira Code", Consolas, monospace', group: "mono" },
  sourceCode: { label: "Source Code Pro", stack: '"Source Code Pro", Consolas, monospace', group: "mono" },
  consolas: { label: "Consolas", stack: 'Consolas, monospace', group: "mono" },
  courier: { label: "Courier New", stack: '"Courier New", monospace', group: "mono" }
};
const AURORA = (() => {
  const PITCH = 3, DOT = 2, LEVELS = 5;
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
  const DEEP = [0.02, 0.22, 0.12], GREEN = [0.05, 0.55, 0.26], TEAL = [0.1, 0.78, 0.62], CORE = [0.92, 1, 0.8];
  const LIME = [0.8, 0.95, 0.25], VIOLET = [0.55, 0.36, 1], PLUM = [0.25, 0.1, 0.45];
  const CURVE = { a: -0.087, b: 1.157, c: -0.262 }, REF_H = 1162;
  const mix = (f, t, k) => [f[0] + (t[0] - f[0]) * k, f[1] + (t[1] - f[1]) * k, f[2] + (t[2] - f[2]) * k];
  const scale = (c, k) => [c[0] * k, c[1] * k, c[2] * k];
  const seeded = (seed) => { let a = seed; return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };
  function bandLight(x, y, w, h) {
    const u = x / w, s = h / REF_H;
    const centre = h * (CURVE.a + CURVE.b * u + CURVE.c * u * u);
    const slope = (h / w) * (CURVE.b + 2 * CURVE.c * u);
    const d = (y - centre) / Math.sqrt(1 + slope * slope) / s;
    const along = 0.7 + 0.3 * Math.exp(-(((x / s - 820) / 800) ** 2));
    const rays = 0.82 + 0.18 * Math.sin(d * 0.11 + Math.sin(x * 0.004) * 3) + 0.08 * Math.sin(d * 0.37 + x * 0.002);
    let light;
    if (d < 0) { const t = Math.exp(d / 250); light = scale(mix(DEEP, mix(GREEN, TEAL, Math.exp(d / 80)), Math.min(1, t * 1.5)), t * 1.55); }
    else { const t = Math.exp(-d / 130); light = scale(mix(PLUM, mix(VIOLET, LIME, Math.exp(-d / 14)), Math.min(1, Math.exp(-d / 40) * 1.1 + t * 0.5)), t * 1.5); }
    return scale(mix(light, CORE, Math.exp(-((d / 24) ** 2)) * 0.85), along * rays);
  }
  let painted = false;
  return function paint() {
    if (painted) return;
    const w = Math.ceil(Math.max(window.screen.width || 0, window.innerWidth));
    const h = Math.ceil(Math.max(window.screen.height || 0, window.innerHeight));
    const canvas = document.createElement("canvas"); canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx || !w || !h) return;
    painted = true;
    const random = seeded(7);
    ctx.fillStyle = "#080908"; ctx.fillRect(0, 0, w, h);
    for (let y = 0, row = 0; y < h; y += PITCH, row++) {
      for (let x = 0, col = 0; x < w; x += PITCH, col++) {
        let [r, g, b] = bandLight(x, y, w, h);
        if (random() < 0.45) {
          const hue = random(), base = 0.05 + 0.09 * random();
          r += base * (hue < 0.33 ? 1.4 : 0.6); g += base * (hue > 0.33 && hue < 0.66 ? 1.3 : 0.7); b += base * (hue > 0.66 ? 1.2 : 0.7);
        }
        const th = BAYER[(row & 3) * 4 + (col & 3)];
        const lv = (v) => Math.round((Math.floor(Math.min(1, Math.max(0, v)) * LEVELS + th) / LEVELS) * 255);
        const q = [lv(r), lv(g), lv(b)];
        if (q[0] + q[1] + q[2] < 6) continue;
        ctx.fillStyle = `rgb(${q[0]},${q[1]},${q[2]})`; ctx.fillRect(x, y, DOT, DOT);
      }
    }
    ctx.globalCompositeOperation = "lighter"; ctx.filter = "blur(36px)"; ctx.globalAlpha = 0.34;
    ctx.drawImage(ctx.canvas, 0, 0);
    ctx.filter = "none"; ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    const fade = ctx.createLinearGradient(0, h * 0.55, 0, h);
    fade.addColorStop(0, "rgb(8 9 8 / 0)"); fade.addColorStop(1, "rgb(8 9 8 / 0.55)");
    ctx.fillStyle = fade; ctx.fillRect(0, 0, w, h);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const root = document.documentElement.style;
      root.setProperty("--aurora-field", `url(${URL.createObjectURL(blob)})`);
      root.setProperty("--aurora-field-size", `${w}px ${h}px`);
    });
  };
})();

function applySkin(key, fontKey) {
  if (!SKINS[key]) key = SKINS.midnight ? "midnight" : SKIN_KEYS[0];
  const root = document.documentElement;
  root.setAttribute("data-skin", key);
  root.style.colorScheme = SKINS[key] && SKINS[key].isDark ? "dark" : "light";
  applyFont(fontKey);
  if (key === "aurora") {
    if (window.requestIdleCallback) window.requestIdleCallback(AURORA, { timeout: 500 });
    else setTimeout(AURORA, 30);
  }
}

function applyFont(fontKey) {
  document.documentElement.style.setProperty("--ui-font", (FONTS[fontKey] || FONTS.skin).stack);
}
