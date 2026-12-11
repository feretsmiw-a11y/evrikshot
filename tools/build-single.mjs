// Builds a fully self-contained HTML file (inline JS + CSS, no external
// requests) from the vite build output. Used for release/ artifacts.
import { readFileSync, writeFileSync, readdirSync, existsSync } from 'node:fs';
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
let js = readFileSync(join(assetsDir, jsName), 'utf8');
const css = readFileSync(join(assetsDir, cssName), 'utf8');

// Drop the modulepreload polyfill: it is the only code that calls fetch().
js = js.replace(/^\(function\(\)\{const e=document\.createElement\("link"\)\.relList.*?\}\)\(\);/, '');

html = html.replace(/<script type="module"[^>]*><\/script>/, () => `<script>\n${js}\n</script>`);
html = html.replace(/<link rel="stylesheet"[^>]*>/, () => `<style>\n${css}\n</style>`);
html = html.replace(/\s*<link rel="modulepreload"[^>]*>/g, '');
// Fully offline: drop the remote webfont, system fonts take over.
html = html.replace(/\s*<link rel="preconnect"[^>]*>/g, '');
html = html.replace(/\s*<link href="https:\/\/fonts\.googleapis\.com[^>]*>/g, '');

const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const out = join(root, 'release', `evrikshot-v${pkg.version}.html`);
writeFileSync(out, html);
console.log(`single-file build -> ${out} (${(html.length / 1024).toFixed(1)} kB)`);
