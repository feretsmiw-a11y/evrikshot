#!/usr/bin/env node
// Сборка веб-бандла и перенос его в Android-проект одной командой.
//
// npm run build:android должен всегда давать APK с ТЕКУЩЕЙ версией игры.
// Шаги: свежий build → иконки/сплэши → cap sync → проверка, что в
// android/app/src/main/assets/public лежит именно свежий бандл (а не старая
// копия, оставшаяся от предыдущей версии).

import { execSync } from 'node:child_process';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const run = (cmd) => {
  console.log(`\n$ ${cmd}`);
  execSync(cmd, { cwd: root, stdio: 'inherit' });
};

run('npm run build');
run('node tools/make-android-icons.mjs');
run('npx cap sync android');

// --- проверка: APK получит ровно то, что собрали сейчас ---------------------
const distIndex = readFileSync(join(root, 'dist', 'index.html'), 'utf8');
const assetIndex = readFileSync(join(root, 'android/app/src/main/assets/public/index.html'), 'utf8');
const jsName = (distIndex.match(/assets\/([\w.-]+\.js)/) || [])[1];
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const gradle = readFileSync(join(root, 'android/app/build.gradle'), 'utf8');

let failed = 0;
const check = (ok, msg) => {
  console.log(`${ok ? '✓' : '✗'} ${msg}`);
  if (!ok) failed++;
};

check(!!jsName, `Vite собрал бандл ${jsName || '(не найден)'}`);
check(
  existsSync(join(root, 'android/app/src/main/assets/public', 'assets', jsName || 'x')),
  `в APK попал ${jsName}`,
);
check(
  assetIndex.replace(/\s+/g, '') === distIndex.replace(/\s+/g, ''),
  'index.html в android/ совпадает со свежим dist/index.html',
);
const nameInJs = readFileSync(join(root, 'android/app/src/main/assets/public', 'assets', jsName || 'x'), 'utf8');
check(nameInJs.includes('evrik-settings'), 'в APK есть настройки и меню 2.0 (маркер evrik-settings)');
check(nameInJs.includes('blitz') && nameInJs.includes('practice'), 'в APK есть режимы Блиц и Тренировка');
check(!nameInJs.includes('fonts.googleapis'), 'в APK нет обращений к Google Fonts (шрифты локальные)');
const vName = (gradle.match(/versionName\s+"([^"]+)"/) || [])[1];
check(vName === pkg.version, `versionName в Gradle (${vName}) = версия из package.json (${pkg.version})`);
const vCode = Number((gradle.match(/versionCode\s+(\d+)/) || [])[1]);
check(vCode > 0, `versionCode = ${vCode}`);

const stamp = statSync(join(root, 'android/app/src/main/assets/public/assets', jsName || 'x')).mtime;
console.log(`\nБандл в Android-проекте обновлён: ${stamp.toISOString()}`);
if (failed) {
  console.error(`\n${failed} проверок не прошло — APK соберётся со старой версией.`);
  process.exit(1);
}
console.log('Android-проект содержит актуальную версию игры.');
