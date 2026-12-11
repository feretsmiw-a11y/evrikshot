// Registers a service worker built entirely from Blobs, so the game works
// offline and installs as a real app without shipping extra files.

const SW_SOURCE = `
const VERSION = '__VERSION__';
const CACHE = 'evrikshot-' + VERSION;

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

// Cache-first for our own assets; network-first for everything else.
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  event.respondWith((async () => {
    const cached = await caches.match(req, { ignoreSearch: true });
    if (cached) return cached;
    try {
      const res = await fetch(req);
      if (res && res.ok) {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
      }
      return res;
    } catch (e) {
      // Offline: fall back to the app shell.
      const shell = await caches.match('./index.html', { ignoreSearch: true });
      if (shell) return shell;
      throw e;
    }
  })());
});
`;

/** Играем внутри Android-приложения (Capacitor), а не в браузере. */
export function isNativeApp() {
  if (typeof window === 'undefined') return false;
  const cap = window.Capacitor;
  if (cap && (cap.isNativePlatform ? cap.isNativePlatform() : cap.getPlatform?.() !== 'web')) return true;
  // Capacitor подкладывает androidBridge в WebView даже без плагинов.
  return /wv\)/.test(navigator.userAgent) && !!window.androidBridge;
}

/**
 * В APK все файлы уже внутри приложения, интернет не нужен — сервис-воркер тут
 * вреден: он кэширует старый бандл и после обновления APK продолжает отдавать
 * первую версию игры. Поэтому в приложении сносим все кэши и найденные воркеры.
 */
async function purgeServiceWorkers() {
  try {
    const regs = await navigator.serviceWorker.getRegistrations();
    await Promise.all(regs.map((r) => r.unregister()));
  } catch (e) { /* старые WebView без API — не страшно */ }
  try {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith('evrikshot-')).map((k) => caches.delete(k)));
  } catch (e) { /* нет Cache API — тоже не страшно */ }
}

export async function registerServiceWorker(version = '1') {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  if (isNativeApp()) {
    await purgeServiceWorkers();
    return;
  }
  if (location.protocol !== 'https:' && location.hostname !== 'localhost') return;
  try {
    const src = SW_SOURCE.replace('__VERSION__', version);
    const url = URL.createObjectURL(new Blob([src], { type: 'text/javascript' }));
    await navigator.serviceWorker.register(url, { scope: './' });
  } catch (e) {
    // Service workers need a secure context; the game works fine without one.
  }
}

// Builds the web app manifest at runtime with generated icons.
export function injectManifest(iconPNG) {
  const icons = [
    { src: iconPNG(192), sizes: '192x192', type: 'image/png', purpose: 'any' },
    { src: iconPNG(512), sizes: '512x512', type: 'image/png', purpose: 'any' },
    { src: iconPNG(512, { maskable: true }), sizes: '512x512', type: 'image/png', purpose: 'maskable' },
  ];
  const manifest = {
    name: 'ЭВРИКШОТ',
    short_name: 'ЭВРИКШОТ',
    description: '2D battle royale со строительством: 30 бойцов, шторм, стены и рампы.',
    start_url: './',
    scope: './',
    display: 'standalone',
    orientation: 'landscape',
    background_color: '#0a111d',
    theme_color: '#0b1220',
    lang: 'ru',
    categories: ['games'],
    icons,
  };
  const blob = new Blob([JSON.stringify(manifest)], { type: 'application/manifest+json' });
  const link = document.createElement('link');
  link.rel = 'manifest';
  link.href = URL.createObjectURL(blob);
  document.head.appendChild(link);
  const theme = document.createElement('meta');
  theme.name = 'theme-color';
  theme.content = '#0b1220';
  document.head.appendChild(theme);
}

let deferredPrompt = null;
export function setupInstallPrompt() {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    document.dispatchEvent(new CustomEvent('app-installable'));
  });
  return {
    get available() {
      return !!deferredPrompt;
    },
    async prompt() {
      if (!deferredPrompt) return false;
      deferredPrompt.prompt();
      const { outcome } = await deferredPrompt.userChoice;
      deferredPrompt = null;
      return outcome === 'accepted';
    },
  };
}

// iOS has no beforeinstallprompt; detect it so we can show a hint.
export function isIOS() {
  return /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}

export function isStandalone() {
  return window.matchMedia?.('(display-mode: standalone)').matches ||
    navigator.standalone === true;
}
