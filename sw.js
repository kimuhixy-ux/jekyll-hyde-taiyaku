// データやコードを更新したら必ず番号を上げる（上げ忘れると端末に古い版が残る）
const CACHE_NAME = 'jekyll-hyde-taiyaku-v20';

// 作品ごとの章の数。オフラインでも全作品を読めるよう、最初に全部取っておく
const BOOK_CHAPTERS = { 'jekyll-hyde': 10, canterville: 7, bartleby: 8, 'sleepy-hollow': 9, usher: 6, 'yellow-wallpaper': 7, 'speckled-band': 8, 'owl-creek': 4, 'gift-of-the-magi': 3, 'monkeys-paw': 3, 'young-goodman-brown': 3, 'desirees-baby': 3, 'to-build-a-fire': 3, 'open-window': 1, hadleyburg: 5, 'man-who-would-be-king': 5, 'country-of-the-blind': 4, araby: 2, 'signal-man': 3, 'garden-party': 3, 'tell-tale-heart': 1, 'red-headed-league': 4, 'rip-van-winkle': 3, 'happy-prince': 3, 'rikki-tikki-tavi': 3, 'open-boat': 7, 'outcasts-of-poker-flat': 3, 'last-leaf': 2, 'dr-heideggers-experiment': 2, 'real-thing': 4, 'cask-of-amontillado': 2, birthmark: 4, 'selfish-giant': 2, eveline: 2, 'ransom-of-red-chief': 3, 'nightingale-and-rose': 2, 'velveteen-rabbit': 3, 'after-twenty-years': 1, 'elephants-child': 2, 'peter-rabbit': 1 };

const CHAPTER_FILES = Object.entries(BOOK_CHAPTERS).flatMap(([id, count]) => [
  `data/${id}/toc.json`,
  ...Array.from({ length: count }, (_, i) => `data/${id}/ch${String(i + 1).padStart(2, '0')}.json`),
]);

const PRECACHE = [
  './',
  'index.html',
  'css/style.css',
  'js/app.js',
  'js/memo.js',
  'manifest.json',
  'data/books.json',
  'data/glossary.json',
  'icons/icon-192.png',
  'icons/icon-512.png',
  ...CHAPTER_FILES,
];

self.addEventListener('install', (event) => {
  // ブラウザに残った古いファイルを拾わないよう、必ずサーバーから取り直す
  const requests = PRECACHE.map((url) => new Request(url, { cache: 'reload' }));
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(requests)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

// 訳の修正をすぐ届けたいので HTML と JSON は network-first、それ以外は cache-first
function isNetworkFirst(request) {
  const url = new URL(request.url);
  return request.mode === 'navigate' || url.pathname.endsWith('.html') || url.pathname.endsWith('.json');
}

async function networkFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  try {
    const res = await fetch(request);
    if (res.ok) cache.put(request, res.clone());
    return res;
  } catch {
    return (await cache.match(request, { ignoreSearch: true })) || Response.error();
  }
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const res = await fetch(request);
  if (res.ok) {
    const cache = await caches.open(CACHE_NAME);
    cache.put(request, res.clone());
  }
  return res;
}

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  // 端末どうしの同期（api/sync）は毎回サーバーの最新を見たいので、キャッシュを通さない
  if (event.request.method !== 'GET' || url.origin !== location.origin || url.pathname.includes('/api/')) return;
  event.respondWith(isNetworkFirst(event.request) ? networkFirst(event.request) : cacheFirst(event.request));
});
