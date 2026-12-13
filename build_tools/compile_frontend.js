/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
const fs = require('fs');
const path = require('path');

const SRC = path.join(__dirname, '../frontend/src');
const DIST = path.join(__dirname, '../frontend/dist');
const Babel = require(path.join(DIST, 'vendor/babel.min.js'));

// Strip the UTF-8 BOM: when files are concatenated a mid-file U+FEFF becomes part of
// the next CSS selector (e.g. "\uFEFF*"), which silently invalidates that rule.
const read = (f) => fs.readFileSync(path.join(SRC, f), 'utf8').replace(/^\uFEFF/, '');
const strip = (code) => code
  .replace(/^\s*import\s+[^;]*;\s*$/gm, '')
  .replace(/export\s+default\s+\w+;?/g, '')
  .replace(/export\s+(const|function|let|class)\s/g, '$1 ');

const MODULES = ['skins.js', 'theme.js', 'icons.jsx', 'ui.jsx', 'ThemePreview.jsx', 'settings.jsx', 'App.jsx'];
const source = MODULES.map((f) => strip(read(f))).join('\n\n');

console.log('Compiling ' + MODULES.join(', ') + ' ...');
let compiled;
try {
  compiled = Babel.transform(source, { presets: [['react', { runtime: 'classic' }]], filename: 'app.jsx' }).code;
} catch (e) {
  console.error('BUILD FAILED:\n' + e.message);
  process.exit(1);
}

const css = read('skins.css') + '\n\n' + read('styles.css');
const icon = fs.readFileSync(path.join(__dirname, '../assets/icon.png')).toString('base64');
const fontsCssPath = path.join(DIST, 'vendor/fonts/fonts.css');
const fontsCss = fs.existsSync(fontsCssPath) ? fs.readFileSync(fontsCssPath, 'utf8').replace(/^\uFEFF/, '') : '';
if (!fontsCss) console.warn('WARNING: vendor/fonts/fonts.css missing - run: python scripts/fetch_fonts.py');

const html = `<!DOCTYPE html>
<!-- TÁC GIẢ : PHẠM HỮU TIẾN -->
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Nexus AI</title>
  <link rel="icon" type="image/png" href="data:image/png;base64,${icon}">
  <script src="./vendor/react.production.min.js"></script>
  <script src="./vendor/react-dom.production.min.js"></script>
  <script src="./vendor/qwebchannel.js"></script>
  <style>
${fontsCss}
  </style>
  <style>
${css}
  </style>
  <style>
    #nx-boot { position: fixed; inset: 0; z-index: 100000; display: grid; place-items: center; background: #f8efe2; color: #211b17; transition: opacity .2s ease; }
    #nx-boot.done { opacity: 0; pointer-events: none; }
    .nx-boot-card { width: min(360px, calc(100vw - 48px)); display: grid; justify-items: center; gap: 10px; font-family: var(--ui-font, system-ui, sans-serif); }
    .nx-boot-card img { width: 72px; height: 72px; border-radius: 20px; }
    .nx-boot-card strong { font-size: 25px; letter-spacing: .01em; }
    .nx-boot-card span { font-size: 12px; opacity: .62; }
    .nx-boot-track { width: 100%; height: 7px; margin-top: 10px; overflow: hidden; border: 1px solid rgb(33 27 23 / .16); border-radius: 999px; background: rgb(255 255 255 / .55); }
    .nx-boot-track i { display: block; width: 8%; height: 100%; border-radius: inherit; background: #7c4dff; transition: width .18s ease; }
  </style>
</head>
<body>
  <div id="nx-boot" role="status" aria-live="polite">
    <div class="nx-boot-card">
      <img src="data:image/png;base64,${icon}" alt="">
      <strong>Nexus AI</strong>
      <span>Đang mở ứng dụng</span>
      <div class="nx-boot-track"><i></i></div>
    </div>
  </div>
  <div id="root"></div>
  <script>
    const { useState, useEffect, useRef, useCallback, useMemo } = React;

${compiled}

    ReactDOM.createRoot(document.getElementById("root")).render(React.createElement(App));
  </script>
</body>
</html>`;

const out = path.join(DIST, 'index.html');
fs.writeFileSync(out, html, 'utf8');
fs.copyFileSync(path.join(__dirname, '../assets/icon.png'), path.join(DIST, 'app-icon.png'));
for (const size of [20, 24, 26, 32, 48, 60, 64, 128]) {
  fs.copyFileSync(path.join(__dirname, `../assets/icon-${size}.png`), path.join(DIST, `app-icon-${size}.png`));
}
console.log('Built frontend/dist/index.html (' + fs.statSync(out).size + ' bytes)');
