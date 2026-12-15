// Builds a fully self-contained HTML file (inline JS + CSS, no external
// requests) from the vite build output. Used for release/ artifacts.
import { readFileSync, writeFileSync, readdirSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const dist = join(root, 'dist');
if (!existsSync(dist)) {
  console.error('Run "npm run build" first — dist/ is missing.');
  process.exit(1);
}

let html = readFileSync(join(dist, 'index.html'), 'utf8');
const assetsDir = join(dist, 'assets');
const assets = readdirSync(assetsDir);

const jsName = assets.find((f) => f.endsWith('.js'));
const cssName = assets.find((f) => f.endsWith('.css'));
if (!jsName || !cssName) {
  console.error('dist/assets must contain exactly one .js and one .css file');
  process.exit(1);
}
let js = readFileSync(join(assetsDir, jsName), 'utf8');
const css = readFileSync(join(assetsDir, cssName), 'utf8');

// Drop the modulepreload polyfill: it is the only code that calls fetch().
js = js.replace(/^\(function\(\)\{const e=document\.createElement\("link"\)\.relList.*?\}\)\(\);/, '');

// Скрипт обязан стоять В КОНЦЕ <body>: в Vite он в <head>, и тогда
// document.getElementById('game') возвращает null — игра не запускалась
// вовсе (в 2.2.0 однофайловая сборка показывала только заставку).
html = html.replace(/<script type="module"[^>]*><\/script>/, '');
const inlineScript = `<script>\n${js}\n</script>`;
if (html.includes('</body>')) {
  html = html.replace('</body>', `${inlineScript}\n</body>`);
} else {
  html += inlineScript;
}
html = html.replace(/<link rel="stylesheet"[^>]*>/, () => `<style>\n${css}\n</style>`);
html = html.replace(/\s*<link rel="modulepreload"[^>]*>/g, '');
// Fully offline: drop the remote webfont, system fonts take over.
html = html.replace(/\s*<link rel="preconnect"[^>]*>/g, '');
html = html.replace(/\s*<link href="https:\/\/fonts\.googleapis\.com[^>]*>/g, '');
// Normalize whitespace-only markup lines so generated release assets pass diff checks.
html = html.replace(/^[ \t]+$/gm, '');

// Шрифты лежат рядом с CSS отдельными .woff2 — в один файл их надо вшить как
// data: URI, иначе в release/index.html текст поедет на системном шрифте.
let inlinedFonts = 0;
html = html.replace(/url\((['"]?)(\.\/)?([\w.-]+\.woff2)\1\)/g, (m, q, dot, name) => {
  const file = join(assetsDir, name);
  if (!existsSync(file)) return m;
  inlinedFonts++;
  const b64 = readFileSync(file).toString('base64');
  return `url(data:font/woff2;base64,${b64})`;
});

const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));

// Одна и та же сборка идёт и в релиз, и как index.html для GitHub Pages —
// иначе на сайте остаётся старая версия игры, пока релиз уже новый.
const targets = [
  join(root, 'release', `evrikshot-v${pkg.version}.html`),
  join(root, 'release', 'index.html'),
];
for (const out of targets) {
  writeFileSync(out, html);
}
const kb = (html.length / 1024).toFixed(1);

const missing = [];
// Игра ищет <canvas id="game"> при старте: скрипт должен стоять ниже него.
const canvasAt = html.indexOf('id="game"');
const scriptAt = html.lastIndexOf('<script>');
if (canvasAt < 0 || scriptAt < canvasAt) missing.push('скрипт после <canvas id="game">');
if (!html.includes('data-map')) missing.push('выбор карты');
if (!html.includes('data-mode')) missing.push('меню 2.0 (карточки режимов)');
if (!html.includes('evrik-settings')) missing.push('настройки');
if (!html.includes('data:font/woff2')) missing.push('вшитые шрифты');
if (inlinedFonts === 0) missing.push('ни одного шрифта не вшито');
console.log(`single-file build -> ${targets.map((t) => t.replace(root + '/', '')).join(', ')} (${kb} kB, шрифтов внутри: ${inlinedFonts})`);
if (missing.length) {
  console.error(`✗ в однофайловой сборке нет: ${missing.join(', ')}`);
  process.exit(1);
}
console.log('✓ однофайловая сборка содержит актуальное меню, настройки и шрифты');
