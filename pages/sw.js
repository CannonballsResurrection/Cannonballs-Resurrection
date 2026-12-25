/*
	The service worker of the hosted page (OURS: the 2002 game had an
	installer). It keeps one copy of the game page in the browser's cache, so
	the installed app starts with no network, and it replaces that copy when
	the site has a new build.

	The site is: index.html (the whole game, one file), version.json (the
	SHA-256 of that file), manifest.webmanifest and the icons.
	web/tools/make_site.py writes the folder.

	Rules:
	- The page comes from the cache when the cache has it. A start does not
	  wait for the network.
	- Each start asks the site for version.json. If the hash there is not
	  the hash of the held copy, the worker downloads the new page, and the
	  next start gets it. The worker tells the page of that start, and the
	  page loads again by itself only while it still shows its start gate.
	- A downloaded page goes into the cache only if its SHA-256 is the one
	  in version.json. A host can give an old page with a new version.json
	  for some minutes after a deploy, and that pair must not stay.
	- No network is not a fault: the check stops, and the next start does
	  it again.
*/
'use strict';

const CACHE = 'cannonballs';
const SCOPE = self.registration.scope; // the folder of the page, with the last slash
const PAGE_PATHS = [new URL(SCOPE).pathname, new URL('index.html', SCOPE).pathname];
const VERSION_URL = new URL('version.json', SCOPE).href;
const EXTRAS = ['manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png']
	.map((name) => new URL(name, SCOPE).href);
const VERSION_TIMEOUT_MS = 15000;

async function sha256(buffer) {
	const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', buffer));
	return Array.from(digest, (byte) => byte.toString(16).padStart(2, '0')).join('');
}

async function siteVersion() {
	const control = new AbortController();
	const timer = setTimeout(() => control.abort(), VERSION_TIMEOUT_MS);
	try {
		const response = await fetch(VERSION_URL, { cache: 'no-store', signal: control.signal });
		if (!response.ok) {
			throw new Error(`version.json: ${response.status}`);
		}
		return await response.json();
	} finally {
		clearTimeout(timer);
	}
}

async function heldVersion() {
	const held = await (await caches.open(CACHE)).match(VERSION_URL);
	return held ? held.json() : null;
}

/** Downloads the page of `version` into the cache. False: the site did not give that page. */
async function store(version) {
	// The browser's own HTTP cache first (the page that the visitor has just
	// loaded), then the network.
	for (const mode of ['default', 'reload']) {
		const response = await fetch(SCOPE, { cache: mode });
		if (!response.ok) {
			continue;
		}
		const body = await response.arrayBuffer();
		if (await sha256(body) !== version.sha256) {
			continue;
		}
		const cache = await caches.open(CACHE);
		await cache.put(SCOPE, new Response(body, { headers: { 'Content-Type': 'text/html; charset=utf-8' } }));
		// The version goes in after its page: a stop between the two leaves
		// the old version, and the next check downloads again.
		await cache.put(VERSION_URL, new Response(JSON.stringify(version), { headers: { 'Content-Type': 'application/json' } }));
		return true;
	}
	return false;
}

let checking = null;            // the check in progress
let lastCheck = Promise.resolve();
const served = new Map();       // client id -> the hash of the page that the client got

/** One check at a time. It never rejects. */
function update() {
	if (!checking) {
		checking = (async function () {
			const version = await siteVersion();
			const held = await heldVersion();
			if (!held || held.sha256 !== version.sha256) {
				await store(version);
			}
		}()).catch(() => {}).finally(() => {
			checking = null;
		});
		lastCheck = checking;
	}
	return checking;
}

/*
	A page says hello when its script runs. The worker answers after the
	check of that start: 'cannonballs-update' if the cache now holds a
	different page from the one that this client got. The page asks, and the
	worker does not announce, because a message that the worker sends on its
	own can come before the page listens.
*/
self.addEventListener('message', (event) => {
	if (!event.data || event.data.type !== 'cannonballs-hello' || !event.source) {
		return;
	}
	const client = event.source;
	event.waitUntil((async function () {
		await lastCheck;
		const got = served.get(client.id);
		served.delete(client.id);
		const held = await heldVersion();
		if (got && held && got !== held.sha256) {
			client.postMessage({ type: 'cannonballs-update', sha256: held.sha256 });
		}
	}()));
});

self.addEventListener('install', (event) => {
	event.waitUntil((async function () {
		if (!(await store(await siteVersion()))) {
			throw new Error('the site gave no page with the hash of version.json');
		}
		// The icons are for the install only. The game does not need them.
		const cache = await caches.open(CACHE);
		await Promise.all(EXTRAS.map((url) => cache.add(url).catch(() => {})));
		await self.skipWaiting();
	}()));
});

self.addEventListener('activate', (event) => {
	event.waitUntil(self.clients.claim());
});

self.addEventListener('fetch', (event) => {
	const request = event.request;
	if (request.method !== 'GET' || !request.url.startsWith(SCOPE) || request.url.split('?')[0] === VERSION_URL) {
		return;
	}
	const isPage = PAGE_PATHS.includes(new URL(request.url).pathname);
	const key = isPage ? SCOPE : request.url; // the page has one copy, whatever the query
	if (isPage && request.mode === 'navigate') {
		const client = event.resultingClientId;
		event.respondWith((async function () {
			const hit = await caches.match(SCOPE);
			const held = hit && await heldVersion();
			if (client && held) {
				served.set(client, held.sha256);
			}
			return hit || fetch(request);
		}()));
		event.waitUntil(update());
		return;
	}
	event.respondWith(caches.match(key).then((hit) => hit || fetch(request)));
});
