/* Pakai Jalan — web version. Reads the same public JSON the Android app reads (no server, no cost). */
'use strict';

const REPO = 'anggada-pujakarya/pakai-jalan';
const RAW = `https://raw.githubusercontent.com/${REPO}/main/data/`;
const FILES = {
  feed: 'feed.json', other: 'other_local.json', brands: 'brands_index.json', meta: 'meta.json',
  news: 'brand_news.json', big: 'bigsize_index.json', archive: 'archive.json',
};
const PAGE = 10;
const AUTO_HOURS = [7, 19];        // automatic updates, Jakarta time (same as the app)
const QUOTA_RESET_HOUR = 9;        // manual updates reset 09:00 Jakarta
const MANUAL_PER_DAY = 3;
const JKT = 7 * 3600e3;
const DAY = 86400e3;

/* ---------- small helpers ---------- */
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem('pj.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('pj.' + k, JSON.stringify(v)); return true; } catch { return false; } },
};
const norm = (t) => String(t ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
const tokens = (q) => norm(q).split(' ').filter(Boolean);
const ISO = /^\d{4}-\d{2}-\d{2}$/;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function pretty(d) {
  if (!d) return null;
  if (!ISO.test(d)) return d;
  const [y, m, dd] = d.split('-').map(Number);
  return `${dd} ${MONTHS[m - 1]} ${y}`;
}
const jktToday = () => new Date(Date.now() + JKT).toISOString().slice(0, 10);
function stamp(iso) {
  if (!iso) return '';
  const t = Date.parse(iso);
  if (isNaN(t)) return '';
  const j = new Date(t + JKT);
  return `${j.getUTCDate()} ${MONTHS[j.getUTCMonth()]}, ${String(j.getUTCHours()).padStart(2, '0')}:${String(j.getUTCMinutes()).padStart(2, '0')} WIB`;
}
/** Most recent 07:00 or 19:00 Jakarta at or before now (ms). */
function lastAutoSlot(now = Date.now()) {
  const j = now + JKT;
  const day = Math.floor(j / DAY) * DAY;
  const slots = [day - DAY + AUTO_HOURS[1] * 3600e3, ...AUTO_HOURS.map((h) => day + h * 3600e3)].filter((s) => s <= j);
  return Math.max(...slots) - JKT;
}
function nextAutoLabel(now = Date.now()) {
  const h = new Date(now + JKT).getUTCHours();
  return h >= AUTO_HOURS[0] && h < AUTO_HOURS[1] ? '19:00' : '07:00';
}
const quotaDay = (now = Date.now()) => new Date(now + JKT - QUOTA_RESET_HOUR * 3600e3).toISOString().slice(0, 10);
function updatesLeft() {
  const q = store.get('quota', {});
  return q.day === quotaDay() ? Math.max(0, MANUAL_PER_DAY - q.used) : MANUAL_PER_DAY;
}
function useUpdate() {
  const q = store.get('quota', {});
  const used = q.day === quotaDay() ? q.used + 1 : 1;
  store.set('quota', { day: quotaDay(), used });
}
const rupiah = (n) => 'Rp ' + Math.round(n).toLocaleString('id-ID');
const fmtNum = (v) => (v % 1 === 0 ? String(v) : String(v));
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.remove('show'), 2600);
}
const icon = {
  back: '<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  share: '<svg viewBox="0 0 24 24"><path d="M12 3v12M7 8l5-5 5 5M5 13v6h14v-6"/></svg>',
  save: '<svg viewBox="0 0 24 24"><path d="M6 3h12v18l-6-4-6 4z"/></svg>',
  ext: '<svg viewBox="0 0 24 24"><path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/></svg>',
  story: '<svg viewBox="0 0 24 24"><rect x="6" y="2" width="12" height="20" rx="3"/><circle cx="12" cy="10" r="3"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
};

/* ---------- data ---------- */
let D = null;          // built snapshot
let docs = null;       // raw json documents

function prepItem(it) {
  const status = String(it.status || '').toUpperCase() === 'RUMOR' ? 'RUMOR' : 'CONFIRMED_RELEASE';
  const tag = ['RELEASED', 'RUMOR', 'PROMO'].includes(String(it.tag || '').toUpperCase())
    ? String(it.tag).toUpperCase() : (status === 'RUMOR' ? 'RUMOR' : 'RELEASED');
  const m = it.metrics || {};
  return {
    ...it, status, tag,
    headline: it.headline || it.model_name || '',
    hot: Number(m.hot_score) || 0,
    images: (it.images || []).filter((u) => /^https?:\/\//.test(u)),
    sources: it.sources || [],
    search: norm([it.model_name, it.headline, it.brand_name, it.brand_city, it.category, it.summary, status, tag,
      (it.materials || []).join(' '), it.sizes_available, it.price_idr,
      status === 'RUMOR' ? 'rumor bocoran upcoming' : 'release rilis'].join(' ')),
  };
}
function prepNews(n) {
  return {
    ...n,
    search: norm([n.title, n.brand_name, n.type_label, (n.places || []).join(' '), (n.brands || []).join(' '),
      (n.featured || []).map((f) => f.name || f).join(' '), (n.bullets || []).join(' ')].join(' ')),
  };
}
const dedupe = (arr) => { const s = new Set(); return arr.filter((x) => x && !s.has(x.id) && s.add(x.id)); };

function build(d) {
  const items = (d.feed?.items || []).map(prepItem);
  const otherSrc = d.other?.items?.length ? d.other.items : [...(d.other?.most_recent || []), ...(d.other?.most_anticipated || [])];
  const other = dedupe(otherSrc.map(prepItem));
  const all = dedupe([...items, ...other]);
  const now = new Set(all.map((i) => i.id));
  const archiveItems = (d.archive?.items || []).map(prepItem).filter((i) => !now.has(i.id));
  const brands = d.brands?.brands || [];
  const extra = d.brands?.extra_brands || [];
  const events = (d.news?.events || []).map(prepNews);
  const deals = (d.news?.deals || []).map(prepNews);
  const archiveNews = [...(d.archive?.events || []), ...(d.archive?.deals || [])].map(prepNews);
  const logos = {};
  for (const b of [...extra, ...brands]) if (b.logo_url) logos[b.id] = b.logo_url;
  const g = d.big || {};
  return {
    items, other, all, radar: all, archiveItems,
    search: [...all, ...archiveItems],
    archived: new Set(archiveItems.map((i) => i.id)),
    brands, extra, events, deals,
    allNews: dedupe([...events, ...deals, ...archiveNews]),
    logos, meta: d.meta || {},
    update: d.brands?.top100_update || null,
    guide: {
      source: g.source || '', asOf: g.as_of, note: g.note || '', groups: g.groups || {},
      brands: (g.brands || []).filter((b) => b.id && b.name && b.max_eu != null),
      capped: new Set(g.capped_at_45?.brands || []), cappedNotes: g.capped_at_45?.exceptions || {},
      cappedNote: g.capped_at_45?.note || '', warnings: g.warnings || [],
    },
  };
}
const findItem = (id) => D.all.find((i) => i.id === id) || D.archiveItems.find((i) => i.id === id) || (savedMap()[id] ? prepItem(savedMap()[id]) : null);
function brandInfo(id) {
  const b = D.brands.find((x) => x.id === id);
  if (b) return { ...b, top: true };
  const e = D.extra.find((x) => x.id === id);
  if (e) return { ...e, short_name: e.name, top: false };
  const it = D.search.find((i) => i.brand_id === id);
  if (it) return { id, name: it.brand_name, short_name: it.brand_name, city: it.brand_city, category: it.category, top: !!it.is_top_100, rank: typeof it.brand_rank === 'number' ? it.brand_rank : null };
  const n = D.allNews.find((x) => x.brand_id === id);
  return n ? { id, name: n.brand_name, short_name: n.brand_name, top: false } : null;
}
function logoHtml(id, name, lg = false) {
  const u = D.logos[id];
  const cls = lg ? ' lg' : '';
  if (u) return `<img class="logo${cls}" src="${esc(u)}" alt="" loading="lazy" onerror="this.outerHTML='<span class=&quot;mono-logo${cls}&quot;>${esc(initials(name))}</span>'">`;
  return `<span class="mono-logo${cls}">${esc(initials(name))}</span>`;
}
const initials = (n) => String(n || '?').replace(/[^A-Za-z0-9 ]/g, '').split(' ').filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase() || '?';

async function fetchAll(bust) {
  const q = bust ? `?t=${Date.now()}` : '';
  const entries = await Promise.all(Object.entries(FILES).map(async ([k, f]) => {
    try {
      const r = await fetch(RAW + f + q, { cache: bust ? 'no-store' : 'default' });
      return [k, r.ok ? await r.json() : null];
    } catch { return [k, null]; }
  }));
  const out = Object.fromEntries(entries);
  if (!out.feed) throw new Error('feed unavailable');
  return out;
}
function cacheDocs(d) {
  store.set('fetchedAt', Date.now());
  if (!store.set('docs', d)) { // too big for this browser: keep the essentials
    store.set('docs', { ...d, archive: null });
  }
}
async function loadData() {
  const cached = store.get('docs', null);
  const fetchedAt = store.get('fetchedAt', 0);
  if (cached && fetchedAt >= lastAutoSlot()) { setDocs(cached); return; }
  try {
    const fresh = await fetchAll(!!cached);
    const before = cached ? new Set(build(cached).all.map((i) => i.id)) : null;
    setDocs(fresh);
    cacheDocs(fresh);
    if (before) {
      const n = D.all.filter((i) => !before.has(i.id)).length;
      if (n) toast(`Auto update · ${n} new card${n > 1 ? 's' : ''}`);
    }
  } catch (e) {
    if (cached) { setDocs(cached); toast('Offline · showing your last update'); return; }
    throw e;
  }
}
function setDocs(d) {
  docs = d;
  D = build(d);
  checkAlerts();
}
async function manualUpdate() {
  if (updatesLeft() <= 0) { toast(`No updates left today · resets 09:00 WIB · auto at ${nextAutoLabel()}`); return; }
  const btn = $('#btn-update');
  btn.classList.add('spin');
  try {
    const before = new Set(D.all.map((i) => i.id));
    const fresh = await fetchAll(true);
    useUpdate();
    setDocs(fresh);
    cacheDocs(fresh);
    const n = D.all.filter((i) => !before.has(i.id)).length;
    toast(`${n ? `${n} new card${n > 1 ? 's' : ''}` : 'Up to date'} · ${updatesLeft()} update${updatesLeft() === 1 ? '' : 's'} left today`);
    renderMain();
  } catch {
    toast('Could not reach the feed. Try again later.');
  } finally { btn.classList.remove('spin'); }
}

/* ---------- saved & alerts ---------- */
const savedMap = () => store.get('saved', {});
const isSaved = (id) => !!savedMap()[id];
function toggleSave(id) {
  const m = savedMap();
  if (m[id]) delete m[id];
  else {
    const it = findItem(id);
    if (!it) return;
    const { search, ...slim } = it;
    m[id] = { ...slim, saved_at: Date.now() };
  }
  store.set('saved', m);
  toast(m[id] ? 'Saved' : 'Removed from saved');
  updateBadges();
  document.querySelectorAll(`[data-save="${CSS.escape(id)}"]`).forEach((b) => b.classList.toggle('on', !!m[id]));
}

const NUM = /(^|[^\d.])(\d{1,2}(?:[.,]5)?)(?!\d)/g;
const estimateEu = (cm) => Math.floor(1.5 * (cm + 1.5) * 2) / 2;
const cmToEu = (cm) => 45 + (cm - 29) * 1.5;
function sizeNums(sizes) {
  const s = String(sizes || '').toUpperCase().trim();
  if (!s) return null;
  const nums = [...s.matchAll(NUM)].map((m) => parseFloat(m[2].replace(',', '.'))).filter((n) => !isNaN(n));
  return nums.length ? { s, nums } : null;
}
function maxEu(sizes) {
  const r = sizeNums(sizes);
  if (!r) return null;
  const { s, nums } = r;
  let v;
  if (s.includes('CM')) v = nums.filter((n) => n >= 15 && n <= 36).map(cmToEu);
  else if (s.startsWith('US')) v = nums.filter((n) => n >= 3 && n <= 16).map((n) => n + 34);
  else if (s.startsWith('UK')) v = nums.filter((n) => n >= 2 && n <= 15).map((n) => n + 34.5);
  else v = nums.filter((n) => n >= 33 && n <= 52);
  return v.length ? Math.max(...v) : null;
}
function rangeEu(sizes) {
  const r = sizeNums(sizes);
  if (!r) return null;
  const { s, nums } = r;
  let v;
  if (s.includes('CM')) v = nums.filter((n) => n >= 15 && n <= 36).map(estimateEu);
  else if (s.startsWith('US')) v = nums.filter((n) => n >= 3 && n <= 16).map((n) => n + 34);
  else if (s.startsWith('UK')) v = nums.filter((n) => n >= 2 && n <= 15).map((n) => n + 34.5);
  else v = nums.filter((n) => n >= 33 && n <= 52);
  return v.length ? [Math.min(...v), Math.max(...v)] : null;
}
const alertCfg = () => store.get('alerts', { enabled: false, eu: [], cm: [] });
const alertActive = (c = alertCfg()) => c.enabled && (c.eu.length || c.cm.length);
function alertMatches(it, c = alertCfg()) {
  const r = rangeEu(it.sizes_available);
  if (!r) return false;
  return [...c.eu, ...c.cm.map(estimateEu)].some((w) => w >= r[0] && w <= r[1]);
}
let newAlerts = [];
function checkAlerts() {
  const c = alertCfg();
  if (!alertActive(c) || !D) { newAlerts = []; updateBadges(); return; }
  const seen = store.get('alertSeen', null);
  const matches = D.all.filter((i) => alertMatches(i, c));
  if (seen === null) { store.set('alertSeen', D.all.map((i) => i.id)); newAlerts = []; }
  else {
    const s = new Set(seen);
    const fresh = matches.filter((i) => !s.has(i.id));
    const told = new Set(store.get('alertNotified', []));
    const untold = fresh.filter((i) => !told.has(i.id));
    if (untold.length) { notify(untold); store.set('alertNotified', [...told, ...untold.map((i) => i.id)].slice(-300)); }
    newAlerts = fresh;
  }
  updateBadges();
}
function markAlertsSeen() {
  store.set('alertSeen', D.all.map((i) => i.id));
  newAlerts = [];
  updateBadges();
}
async function notify(fresh) {
  try {
    if (!('Notification' in window) || Notification.permission !== 'granted') return;
    const reg = await navigator.serviceWorker?.getRegistration();
    const body = fresh.slice(0, 3).map((i) => i.headline).join(' · ');
    const title = `${fresh.length} new drop${fresh.length > 1 ? 's' : ''} in your size`;
    if (reg) reg.showNotification(title, { body, icon: 'icons/icon-192.png', tag: 'size-alerts', data: { url: '#/alerts' } });
    else new Notification(title, { body, icon: 'icons/icon-192.png' });
  } catch { /* notifications are optional */ }
}
function updateBadges() {
  const n = Object.keys(savedMap()).length;
  $('#saved-count').textContent = n ? String(n) : '';
  $('#alert-count').textContent = newAlerts.length ? String(newAlerts.length) : '';
}

/* ---------- shared pieces ---------- */
function statusLine(it) {
  const today = jktToday();
  const rel = ISO.test(it.release_date || '') ? it.release_date : null;
  const future = rel && rel > today;
  if (it.status === 'CONFIRMED_RELEASE') {
    if (future) return `DROPS · ${pretty(rel)}`;
    if (rel) return `RELEASE · ${pretty(rel)}`;
    return 'RELEASED';
  }
  if (future) return `RUMOR · drops ${pretty(rel)}`;
  if (it.rumor_date) return `RUMOR · ${pretty(it.rumor_date)}`;
  return 'RUMOR';
}
function newestKey(it, today = jktToday()) {
  const rel = ISO.test(it.release_date || '') ? it.release_date : null;
  if (rel) return rel < today ? rel : today;
  return [it.rumor_date, it.sort_date, it.discovered_at].filter(Boolean).sort().pop() || '';
}
function sortItems(list, sort) {
  const t = jktToday();
  const a = [...list];
  if (sort === 'newest') a.sort((x, y) => newestKey(y, t).localeCompare(newestKey(x, t)) || y.hot - x.hot);
  else a.sort((x, y) => y.hot - x.hot || ((y.metrics?.article_count || 0) - (x.metrics?.article_count || 0)));
  return a;
}
const CAT_CHIPS = ['All', 'Sneakers & Running', 'Formal/Dress', 'Outdoor', 'Football & Futsal', 'Basketball', 'Sandal', 'Safety'];
const catMatch = (chip, c) => chip === 'All' || (chip === 'Outdoor' ? c === 'Outdoor & Mountain' : chip === 'Safety' ? c === 'Safety Shoes' : c === chip);
const DIR_CATS = ['Sneakers & Running', 'Formal/Dress', 'Outdoor & Mountain', 'Football & Futsal', 'Basketball', 'Sandal', 'Safety Shoes'];
const buyLabel = (c) => ({ RTW: 'ready stock', PO: 'pre-order', MTO: 'made to order', BESPOKE: 'bespoke', LOTTERY: 'IG lottery' }[c] || String(c).toLowerCase());
const euLabel = (v) => 'EU ' + fmtNum(v);
function bigNote(it) {
  const g = D.guide;
  const id = it.brand_id;
  if (g.cappedNotes[id]) return g.cappedNotes[id];
  if (g.capped.has(id)) return 'This brand stops at EU 45';
  const b = g.brands.find((x) => x.id === id);
  if (b) return `Goes up to ${euLabel(b.max_eu)} · ${(b.buy || []).map(buyLabel).join(' / ')}`;
  const m = maxEu(it.sizes_available);
  return m ? `Up to ${euLabel(m)}` : null;
}
function img(u, cls = '') {
  return `<img class="${cls}" src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">`;
}

function card(it, opts = {}) {
  const pic = it.images[0];
  const rank = typeof it.brand_rank === 'number' ? `#${it.brand_rank}` : '';
  const arch = D.archived.has(it.id) ? '<span class="tag dark">ARCHIVE</span>' : '';
  const nw = it.new_arrival ? '<span class="tag acid">NEW</span>' : '';
  const note = opts.big ? bigNote(it) : null;
  return `<article class="card" data-open="${esc(it.id)}">
    <div class="ph"><div class="noimg">${esc(initials(it.brand_name))}</div>${pic ? img(pic) : ''}
      <div class="tagpos"><span class="tag ${it.tag}">${it.tag}</span>${nw}${arch}</div>
      <div class="acts">
        <button class="round" data-share="${esc(it.id)}" aria-label="Share">${icon.share}</button>
        <button class="round ${isSaved(it.id) ? 'on' : ''}" data-save="${esc(it.id)}" aria-label="Save">${icon.save}</button>
      </div>
    </div>
    <div class="body">
      <div class="meta">${logoHtml(it.brand_id, it.brand_name)}<span>${esc(it.brand_name)}</span>${rank ? `<span class="mono">${rank}</span>` : ''}<span class="hot">HOT ${Math.round(it.hot)}</span></div>
      <h3>${esc(it.headline)}</h3>
      <div class="mono" style="color:var(--muted)">${esc(statusLine(it))}</div>
      ${it.price_idr ? `<div class="price">${esc(it.price_idr)}</div>` : ''}
      ${it.promo_note ? `<div class="note">${esc(it.promo_note)}</div>` : ''}
      ${note ? `<div class="bignote">${esc(note)}</div>` : ''}
    </div>
  </article>`;
}
function eventStatus(n) {
  if (n.status && n.status !== 'REPORTED') return n.status;
  const t = jktToday();
  if (n.start && n.start > t) return 'UPCOMING';
  if (n.end && n.end < t) return 'PAST';
  if (n.start || n.end) return 'ONGOING';
  return null;
}
function newsCard(n) {
  const st = eventStatus(n);
  const stLabel = { UPCOMING: 'UPCOMING', ONGOING: 'ON NOW', PAST: 'ENDED' }[st];
  const pic = (n.images || [])[0];
  const brandChips = (n.brands || []).map((b) => `<button class="chip" data-q="${esc(b)}">${esc(b)}</button>`).join('');
  const feat = (n.featured || []).map((f) => {
    const name = f.name || f;
    return f.item_id ? `<button class="chip" data-open-item="${esc(f.item_id)}">${esc(name)}</button>` : `<button class="chip" data-q="${esc(name)}">${esc(name)}</button>`;
  }).join('');
  const realBrand = !String(n.brand_id || '').startsWith('festival-');
  return `<article class="card ev">
    ${pic ? `<div class="ph">${img(pic)}<div class="tagpos">${stLabel ? `<span class="tag ${st}">${stLabel}</span>` : ''}<span class="tag dark">${esc((n.type_label || (n.kind === 'deal' ? 'Deal' : 'Event')).toUpperCase())}</span></div></div>` : ''}
    <div class="body">
      ${!pic ? `<div class="row">${stLabel ? `<span class="tag ${st}">${stLabel}</span>` : ''}<span class="tag EVENT">${esc((n.type_label || 'Event').toUpperCase())}</span></div>` : ''}
      <div class="meta">${realBrand ? logoHtml(n.brand_id, n.brand_name) : ''}${realBrand ? `<button class="link" data-brand="${esc(n.brand_id)}">${esc(n.brand_name)}</button>` : `<span>${esc(n.brand_name)}</span>`}${n.date_label ? `<span class="mono">${esc(n.date_label)}</span>` : ''}</div>
      <h3>${esc(n.title)}</h3>
      ${n.deal ? `<div class="note">${esc(n.deal)}</div>` : ''}
      ${(n.bullets || []).length ? `<ul>${n.bullets.map((b) => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}
      ${brandChips || feat ? `<div class="chips" style="padding:4px 0 0">${brandChips}${feat}</div>` : ''}
      ${(n.sources || []).length ? `<div class="srcs">${n.sources.slice(0, 6).map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher || 'Source')} ↗</a>`).join('')}</div>` : ''}
    </div>
  </article>`;
}
function pagerHtml(total, page, key) {
  const count = Math.max(1, Math.ceil(total / PAGE));
  if (count <= 1) return '';
  let pages;
  if (count <= 7) pages = [...Array(count).keys()];
  else {
    const set = new Set([0, count - 1, page - 1, page, page + 1].filter((p) => p >= 0 && p < count));
    pages = [...set].sort((a, b) => a - b);
  }
  let out = '', prev = -1;
  for (const p of pages) {
    if (prev >= 0 && p - prev > 1) out += '<span>…</span>';
    out += `<button class="${p === page ? 'on' : ''}" data-page="${p}" data-pkey="${esc(key)}">${p + 1}</button>`;
    prev = p;
  }
  return `<div class="pager">${out}</div>`;
}
const pages = {}; // page per list key (kept until the tab is closed, like the app's session memory)
function paged(list, key, render) {
  const count = Math.max(1, Math.ceil(list.length / PAGE));
  const p = Math.min(pages[key] || 0, count - 1);
  return `<div class="grid">${list.slice(p * PAGE, p * PAGE + PAGE).map(render).join('')}</div>${pagerHtml(list.length, p, key)}`;
}
const chips = (opts, cur, attr, extra = '') => `<div class="chips">${opts.map(([v, l]) => `<button class="chip ${extra} ${v === cur ? 'on' : ''}" data-${attr}="${esc(v)}">${esc(l)}</button>`).join('')}</div>`;
const empty = (title, body) => `<div class="empty"><b>${esc(title)}</b>${esc(body)}</div>`;

/* ---------- views ---------- */
const S = store.get('ui', {}) || {};
const ui = {
  tab: 'radar',
  section: S.section || 'releases', scope: S.scope || 'all', cat: S.cat || 'All', status: S.status || 'ALL', sort: S.sort || 'hot',
  brand: null, otherSort: S.otherSort || 'hot',
  dirAct: 'ALL', dirTier: 0, dirCat: '', dirQ: '',
  bigMode: S.bigMode || 'cards', bigMin: S.bigMin || 45, bigSort: S.bigSort || 'hot', bigGroup: 'all',
  q: '', qTag: 'ALL',
};
const saveUi = () => store.set('ui', { section: ui.section, scope: ui.scope, cat: ui.cat, status: ui.status, sort: ui.sort, otherSort: ui.otherSort, bigMode: ui.bigMode, bigMin: ui.bigMin, bigSort: ui.bigSort });

function viewRadar() {
  const scoped = (arr) => arr.filter((i) => (ui.brand ? i.brand_id === ui.brand : ui.scope === 'all' || i.is_top_100));
  const rel = sortItems(scoped(D.radar).filter((i) => catMatch(ui.cat, i.category) && (ui.status === 'ALL' || i.tag === ui.status)), ui.sort);
  const promos = sortItems(scoped(D.radar).filter((i) => i.tag === 'PROMO' && catMatch(ui.cat, i.category)), ui.sort);
  const deals = D.deals.filter((n) => (ui.brand ? n.brand_id === ui.brand : ui.scope === 'all' || n.is_top_100));
  const events = D.events.filter((n) => (ui.brand ? n.brand_id === ui.brand : ui.scope === 'all' || n.is_top_100));
  const m = D.meta;
  const brandName = ui.brand ? (brandInfo(ui.brand)?.short_name || ui.brand) : null;
  let body = '';
  const key = `radar|${ui.section}|${ui.scope}|${ui.cat}|${ui.status}|${ui.sort}|${ui.brand}`;
  if (ui.section === 'events') {
    body = events.length ? paged(events, key, newsCard) : empty('No brand events right now', 'Launch events, pop-ups, exhibitions, store openings, races and festivals by local brands appear here.');
  } else if (ui.section === 'promo') {
    body = `${deals.length ? `<div class="grid" style="margin-bottom:14px">${deals.map(newsCard).join('')}</div>` : ''}${promos.length ? paged(promos, key, card) : (deals.length ? '' : empty('No promos right now', 'Price drops, discounts, cashback and bundles on local shoes show up here.'))}`;
  } else {
    body = rel.length ? paged(rel, key, card) : empty('Nothing here yet', 'Try another filter.');
  }
  const counts = { releases: rel.length, promo: promos.length + deals.length, events: events.length };
  return `
    <h1>Release Radar</h1>
    <p class="sub">${m.last_crawl_at ? `Crawled ${esc(stamp(m.last_crawl_at))}` : ''} · next auto update ${nextAutoLabel()} WIB · ${updatesLeft()}/${MANUAL_PER_DAY} manual updates left</p>
    ${installBanner()}
    ${newAlerts.length ? `<div class="banner"><strong>${newAlerts.length} new drop${newAlerts.length > 1 ? 's' : ''} in your size</strong><button class="link" data-go="#/alerts">See them</button></div>` : ''}
    <div class="seg">${[['releases', 'Releases'], ['promo', 'Promo'], ['events', 'Events']].map(([v, l]) => `<button class="${ui.section === v ? 'on' : ''}" data-section="${v}">${l}<small>${counts[v]}</small></button>`).join('')}</div>
    ${brandName ? `<div class="banner"><strong>Only ${esc(brandName)}</strong><button class="link" data-clear-brand>Show all brands</button></div>`
    : chips([['all', 'All local'], ['top', 'Top 100']], ui.scope, 'scope', 'acid')}
    ${ui.section !== 'events' ? chips(CAT_CHIPS.map((c) => [c, c]), ui.cat, 'cat') : ''}
    ${ui.section === 'releases' ? chips([['ALL', 'All'], ['RELEASED', 'Released'], ['RUMOR', 'Rumor'], ['PROMO', 'Promo']], ui.status, 'status') : ''}
    ${ui.section !== 'events' ? `<div class="toolbar"><span>${ui.section === 'promo' ? promos.length : rel.length} cards</span><button class="sort" data-sort-toggle>${ui.sort === 'hot' ? 'Hot Stuff' : 'Newest'} ⇅</button></div>` : ''}
    ${body}
    <p class="footer">Data from the Pakai Jalan crawler · Vibe-coded by Snorbro</p>`;
}

function viewOther() {
  const list = ui.otherSort === 'hot'
    ? [...D.other].sort((a, b) => (b.other_score || 0) - (a.other_score || 0) || b.hot - a.hot)
    : sortItems(D.other, 'newest');
  return `<h1>Other Local</h1>
    <p class="sub">Verified Indonesian brands outside the Top 100: trending by searches and newest.</p>
    <div class="toolbar"><span>${list.length} cards</span><button class="sort" data-other-sort>${ui.otherSort === 'hot' ? 'Hot Stuff' : 'Newest'} ⇅</button></div>
    ${list.length ? paged(list, `other|${ui.otherSort}`, card) : empty('No other local cards yet', 'Check back after the next update.')}`;
}

function brandActivity(id) {
  const its = D.radar.filter((i) => i.brand_id === id);
  return {
    rel: its.filter((i) => i.tag === 'RELEASED' || i.tag === 'RUMOR').length,
    promo: its.filter((i) => i.tag === 'PROMO').length + D.deals.filter((n) => n.brand_id === id).length,
    ev: D.events.filter((n) => n.brand_id === id).length,
  };
}
function viewTop() {
  const toks = tokens(ui.dirQ);
  const rows = D.brands.filter((b) => {
    if (ui.dirTier && b.tier !== ui.dirTier) return false;
    if (ui.dirCat && b.category !== ui.dirCat) return false;
    const hay = norm(`${b.name} ${b.short_name} ${b.category} ${b.city} ${(b.social_handles || []).join(' ')} tier ${b.tier}`);
    if (!toks.every((t) => hay.includes(t))) return false;
    if (ui.dirAct === 'ALL') return true;
    const a = brandActivity(b.id);
    return ui.dirAct === 'RELEASED' ? a.rel > 0 : ui.dirAct === 'PROMO' ? a.promo > 0 : a.ev > 0;
  }).sort((a, b) => a.rank - b.rank);
  const up = D.update;
  const row = (b) => {
    const a = brandActivity(b.id);
    const mv = b.previous_rank != null ? b.previous_rank - b.rank : null;
    return `<div class="brandrow" data-brand="${esc(b.id)}">
      <div class="rk">#${b.rank}${mv ? `<div class="move ${mv > 0 ? 'up' : 'down'}">${mv > 0 ? '▲' : '▼'}${Math.abs(mv)}</div>` : ''}</div>
      ${logoHtml(b.id, b.short_name)}
      <div class="info"><div class="nm">${esc(b.short_name || b.name)} ${b.new_in_top100 ? '<span class="tag acid">NEW IN TOP 100</span>' : ''}</div>
        <div class="meta">${esc(b.city || '')} · ${esc(b.category || '')} · Tier ${b.tier}</div></div>
      <div class="cnt">${a.rel ? `<span class="tag RELEASED">${a.rel}</span>` : ''}${a.promo ? `<span class="tag PROMO">${a.promo}</span>` : ''}${a.ev ? `<span class="tag EVENT">${a.ev}</span>` : ''}</div>
    </div>`;
  };
  const extra = D.extra.filter((b) => toks.every((t) => norm(`${b.name} ${b.city} ${b.category}`).includes(t)));
  return `<h1>Top 100</h1>
    <p class="sub">Indonesian footwear brands, re-ranked on the 24th of every month. <button class="link" data-go="#/rules">How ranks work</button></p>
    ${up ? `<div class="banner"><strong>Top 100 re-ranked · ${esc(pretty((up.date || '').slice(0, 10)) || up.month)}</strong>
      ${(up.promoted || []).length ? `In: ${esc(up.promoted.map((p) => `${p.name} #${p.rank}`).join(', '))}<br>` : ''}
      ${(up.demoted || []).length ? `Out: ${esc(up.demoted.map((p) => `${p.name} (was #${p.old_rank})`).join(', '))}` : ''}</div>` : ''}
    <div class="searchbox"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><input id="dir-q" type="search" placeholder="Search brands, cities…" value="${esc(ui.dirQ)}"></div>
    ${chips([['ALL', 'All'], ['RELEASED', 'Released'], ['PROMO', 'Promo'], ['EVENTS', 'Events']], ui.dirAct, 'dir-act', 'acid')}
    ${chips([[0, 'All tiers'], [1, 'Tier 1'], [2, 'Tier 2'], [3, 'Tier 3'], [4, 'Tier 4'], [5, 'Tier 5']], ui.dirTier, 'dir-tier')}
    ${chips([['', 'All categories'], ...DIR_CATS.map((c) => [c, c])], ui.dirCat, 'dir-cat')}
    <div class="list">${rows.map(row).join('') || empty('No brand matches', 'Try another filter.')}</div>
    ${ui.dirAct === 'ALL' && !ui.dirTier && !ui.dirCat && extra.length ? `<h2>More verified local brands (${extra.length})</h2>
      <div class="list">${extra.map((b) => `<div class="brandrow" data-brand="${esc(b.id)}"><div class="rk">·</div>${logoHtml(b.id, b.name)}<div class="info"><div class="nm">${esc(b.name)}</div><div class="meta">${esc(b.city || '')} · ${esc(b.category || '')}</div></div></div>`).join('')}</div>` : ''}`;
}

function footSvg(cm) {
  const h = 120 + (cm - 26) * 9; // grows with the slider
  return `<svg class="foot" viewBox="0 0 120 260" style="height:${h}px" aria-hidden="true">
    <g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
      <path d="M38 250c-14-2-20-18-19-36 1-22 8-38 9-58 1-18-8-34-8-56 0-30 14-52 36-54 22-2 40 12 44 34 3 18-4 34-6 50-2 18 2 34 1 54-1 36-14 60-29 66-9 3-19 2-28 0z"/>
      <ellipse cx="48" cy="34" rx="11" ry="14"/><ellipse cx="70" cy="30" rx="8" ry="10"/><ellipse cx="86" cy="36" rx="7" ry="9"/>
      <ellipse cx="99" cy="47" rx="6" ry="8"/><ellipse cx="107" cy="61" rx="5" ry="7"/>
    </g>
    <g stroke="var(--acid)" stroke-width="1.6"><path d="M6 22v228M2 22h8M2 250h8"/></g>
  </svg>`;
}
function bigMatches(cm) {
  const need = estimateEu(cm);
  return D.guide.brands.map((b) => {
    const pts = (b.cm || []).map(([eu, c, basis]) => ({ eu, foot: basis === 'insole' ? c - 1 : basis === 'outsole' ? c - 1.5 : c }));
    const custom = (b.buy || []).includes('BESPOKE');
    const chart = pts.filter((p) => p.foot >= cm - 0.05).sort((x, y) => x.eu - y.eu)[0];
    if (chart) return { b, eu: chart.eu, fits: chart.eu <= b.max_eu || custom, chart: true };
    if (pts.length) {
      const top = pts.reduce((x, y) => (y.foot > x.foot ? y : x));
      const needed = top.eu + (cm - top.foot) * 1.5;
      const fits = b.max_eu >= needed - 0.25 || custom;
      return { b, eu: fits ? Math.ceil(needed) : null, fits };
    }
    return { b, eu: null, fits: b.max_eu >= need || custom };
  }).sort((x, y) => (y.fits - x.fits) || ((y.eu != null) - (x.eu != null)) || (((x.b.buy || []).includes('RTW') ? 0 : 1) - ((y.b.buy || []).includes('RTW') ? 0 : 1)) || y.b.max_eu - x.b.max_eu);
}
function guideCard(b, extraLine = '', dim = false) {
  return `<div class="gbrand ${dim ? 'nofit' : ''}">
    <div class="hd"><b>${esc(b.name)}</b><span class="tag acid">${esc(euLabel(b.max_eu))}</span></div>
    ${extraLine}
    <p class="meta">${esc((b.buy || []).map(buyLabel).join(' · '))}${b.price ? ` · ${esc(b.price)}` : ''}</p>
    ${b.range ? `<p>${esc(b.range)}</p>` : ''}
    ${b.models ? `<p class="meta">${esc(b.models)}</p>` : ''}
    ${b.note ? `<p class="note">${esc(b.note)}</p>` : ''}
    ${(b.where || []).length ? `<div class="where">${b.where.filter((w) => /^https:\/\//.test(w[1])).map(([l, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(l)} ↗</a>`).join('')}</div>` : ''}
  </div>`;
}
function viewBig() {
  const g = D.guide;
  let body = '';
  if (ui.bigMode === 'cards') {
    const list = sortItems(D.all.filter((i) => (maxEu(i.sizes_available) || 0) >= ui.bigMin), ui.bigSort);
    body = `${chips([45, 46, 47, 48].map((v) => [v, `EU ${v}+`]), ui.bigMin, 'big-min', 'acid')}
      <div class="toolbar"><span>${list.length} cards listed up to EU ${ui.bigMin} or bigger</span><button class="sort" data-big-sort>${ui.bigSort === 'hot' ? 'Hot Stuff' : 'Newest'} ⇅</button></div>
      ${list.length ? paged(list, `big|${ui.bigMin}|${ui.bigSort}`, (i) => card(i, { big: true })) : empty('No big sizes in the feed right now', 'Open the Brand guide for brands that make EU 46–50.')}`;
  } else if (ui.bigMode === 'guide') {
    const groups = Object.entries(g.groups);
    const list = g.brands.filter((b) => ui.bigGroup === 'all' || b.group === ui.bigGroup).sort((a, b) => b.max_eu - a.max_eu);
    body = `${g.warnings.map((w) => `<div class="banner">${esc(w)}</div>`).join('')}
      ${chips([['all', 'All'], ...groups], ui.bigGroup, 'big-group')}
      <div class="grid">${list.map((b) => guideCard(b)).join('')}</div>
      ${g.capped.size ? `<h2>Stops at EU 45</h2><p class="sub">${esc(g.cappedNote)}</p>
        <div class="list">${[...g.capped].map((id) => `<div class="brandrow" data-brand="${esc(id)}">${logoHtml(id, brandInfo(id)?.short_name || id)}<div class="info"><div class="nm">${esc(brandInfo(id)?.short_name || id)}</div>${g.cappedNotes[id] ? `<div class="meta">${esc(g.cappedNotes[id])}</div>` : ''}</div></div>`).join('')}</div>` : ''}
      <p class="footer">${esc(g.source)}${g.asOf ? ` · ${esc(g.asOf)}` : ''}</p>`;
  } else {
    const cm = store.get('footCm', 30);
    const ms = bigMatches(cm);
    const fit = ms.filter((m) => m.fits);
    body = `<div class="panel" style="text-align:center">
        <div class="bigread"><span id="foot-read">${cm.toFixed(1)}</span><small> cm foot</small></div>
        <div class="meta" style="justify-content:center">≈ EU <span id="foot-eu">${fmtNum(estimateEu(cm))}</span> (with ~1.5 cm toe room)</div>
        <div id="foot-wrap">${footSvg(cm)}</div>
        <input class="slider" id="foot-cm" type="range" min="24" max="35" step="0.5" value="${cm}" aria-label="Foot length in cm">
        <p class="sub">Stand on paper, mark heel and longest toe, measure in cm.</p>
        <button class="btn small" data-alert-cm="${cm}">Alert me for ${cm.toFixed(1)} cm drops</button>
      </div>
      <h2>${fit.length} brands should fit</h2>
      <div class="grid">${ms.map((m) => guideCard(m.b, m.eu != null ? `<p class="bignote">${m.fits ? 'Try' : 'Would need'} ${euLabel(m.eu)}${m.chart ? ' (from its size chart)' : ''}</p>` : (m.fits ? '' : '<p class="meta">Too small for this foot</p>'), !m.fits)).join('')}</div>`;
  }
  return `<h1>Get It Big</h1>
    <p class="sub">Shoes in EU 45–50 (foot 29–35 cm) from local brands.</p>
    <div class="seg">${[['cards', 'Cards'], ['guide', 'Brand guide'], ['size', 'My size']].map(([v, l]) => `<button class="${ui.bigMode === v ? 'on' : ''}" data-big-mode="${v}">${l}</button>`).join('')}</div>
    ${body}`;
}

function viewSearch() {
  const toks = tokens(ui.q);
  const has = toks.length || ui.qTag !== 'ALL';
  let res = '';
  if (has) {
    const cards = D.search.filter((i) => (ui.qTag === 'ALL' || i.tag === ui.qTag) && toks.every((t) => i.search.includes(t))).sort((a, b) => b.hot - a.hot);
    const brands = toks.length ? [...D.brands.map((b) => ({ id: b.id, name: b.short_name || b.name, sub: `#${b.rank} · ${b.city}` })), ...D.extra.map((b) => ({ id: b.id, name: b.name, sub: b.city || '' }))]
      .filter((b) => toks.every((t) => norm(`${b.name} ${b.sub}`).includes(t))).slice(0, 6) : [];
    const news = toks.length && ui.qTag === 'ALL' ? D.allNews.filter((n) => toks.every((t) => n.search.includes(t))).slice(0, 6) : [];
    res = `${brands.length ? `<h2>Brands</h2><div class="list">${brands.map((b) => `<div class="brandrow" data-brand="${esc(b.id)}">${logoHtml(b.id, b.name)}<div class="info"><div class="nm">${esc(b.name)}</div><div class="meta">${esc(b.sub)}</div></div></div>`).join('')}</div>` : ''}
      ${news.length ? `<h2>Events & deals</h2><div class="grid">${news.map(newsCard).join('')}</div>` : ''}
      <h2>${cards.length} card${cards.length === 1 ? '' : 's'}</h2>
      ${cards.length ? paged(cards, `search|${ui.q}|${ui.qTag}`, card) : empty('No matches', 'Search covers today\'s cards and the last 90 days.')}`;
  } else {
    res = `<p class="sub">Try one of these:</p><div class="chips">${['Vibram', 'Carbon', 'Cordovan', 'Suede', 'Waterproof', 'Bandung', 'Futsal', 'Boots'].map((s) => `<button class="chip" data-q="${s}">${s}</button>`).join('')}</div>`;
  }
  return `<h1>Search</h1>
    <div class="searchbox"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><input id="q" type="search" placeholder="Model, brand, material, city…" value="${esc(ui.q)}" autocomplete="off"></div>
    ${chips([['ALL', 'All'], ['RELEASED', 'Released'], ['RUMOR', 'Rumor'], ['PROMO', 'Promo']], ui.qTag, 'qtag')}
    <div id="results">${res}</div>`;
}

const VIEWS = { radar: viewRadar, other: viewOther, top: viewTop, big: viewBig, search: viewSearch };
function renderMain(keepScroll = false) {
  const y = window.scrollY;
  $('#main').innerHTML = VIEWS[ui.tab]();
  document.querySelectorAll('#tabs a').forEach((a) => a.classList.toggle('on', a.dataset.tab === ui.tab));
  if (keepScroll) window.scrollTo(0, y);
}
function rerenderResults() {
  const html = viewSearch();
  const tmp = document.createElement('div');
  tmp.innerHTML = html;
  $('#results').replaceWith(tmp.querySelector('#results'));
}

/* ---------- sheets (detail, brand page, dialogs) ---------- */
const CONF = {
  CONFIRMED: ['Confirmed', "On the brand's official store"],
  REPORTED: ['Reported', 'Covered by 2+ independent sources'],
  SPOTTED: ['Spotted', 'Shared by the app owner; waiting for store or news confirmation'],
  SINGLE_SOURCE: ['Single source', 'Only one article so far'],
};
function scoreBar(label, value, pct, hot = false) {
  return `<div class="bar-row"><div class="lbl"><span>${esc(label)}</span><span class="mono">${esc(value)}</span></div><div class="meter ${hot ? 'hotm' : ''}"><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></div></div>`;
}
function priceHistoryHtml(it) {
  const h = (it.price_history || []).filter((p) => Array.isArray(p) && p.length === 2);
  if (h.length < 2) return '';
  const lo = Math.min(...h.map((p) => p[1]));
  const peak = Math.max(...h.map((p) => p[1]));
  const now = h[h.length - 1][1];
  const drop = peak > now ? Math.round(((peak - now) * 100) / peak) : 0;
  return `<div class="panel"><h4>Price history</h4>
    <div class="meta">${h.map((p) => `${pretty(p[0])}: ${rupiah(p[1])}`).join(' → ')}</div>
    <div class="meta" style="margin-top:6px">${now === lo ? '<span class="tag RELEASED">LOWEST SEEN</span>' : `Lowest seen ${rupiah(lo)}`}${drop ? ` · ${drop}% below its highest price` : ''}</div></div>`;
}
function detailHtml(it) {
  const m = it.metrics || {};
  const conf = CONF[String(it.confidence || '').toUpperCase()] || CONF.SINGLE_SOURCE;
  const big = maxEu(it.sizes_available) >= 45 ? bigNote(it) : null;
  const rank = typeof it.brand_rank === 'number' ? `#${it.brand_rank}` : (it.brand_rank || '');
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">${esc(it.headline)}</div>
      <button class="icon-btn" data-share="${esc(it.id)}" aria-label="Share">${icon.share}</button>
      <button class="icon-btn round ${isSaved(it.id) ? 'on' : ''}" style="background:transparent;color:inherit" data-save="${esc(it.id)}" aria-label="Save">${icon.save}</button></div>
    <div class="inner">
      ${D.archived.has(it.id) ? '<div class="banner">From the 90-day archive: this card is no longer on the Radar.</div>' : ''}
      ${it.images.length ? `<div class="gallery">${it.images.map((u) => img(u)).join('')}</div>` : ''}
      <div class="row"><span class="tag ${it.tag}">${it.tag}</span>${it.new_arrival ? '<span class="tag acid">NEW</span>' : ''}<span class="mono" style="color:var(--muted)">${esc(statusLine(it))}</span></div>
      <h1>${esc(it.headline)}</h1>
      <div class="meta" style="margin-bottom:8px">${logoHtml(it.brand_id, it.brand_name)}<button class="link" data-brand="${esc(it.brand_id)}">${esc(it.brand_name)}</button>${rank ? `<span class="mono">${esc(rank)}</span>` : ''}${it.brand_city ? `<span>${esc(it.brand_city)}</span>` : ''}</div>
      ${it.price_idr ? `<div class="price" style="font-size:22px">${esc(it.price_idr)}</div>` : ''}
      ${it.promo_note ? `<div class="note" style="font-size:14px">${esc(it.promo_note)}</div>` : ''}
      ${big ? `<div class="bignote" style="font-size:14px">${esc(big)}</div>` : ''}
      <div class="row" style="margin:14px 0">
        ${it.official_url ? `<a class="btn" href="${esc(it.official_url)}" target="_blank" rel="noopener">${icon.ext} Official store</a>` : ''}
        <button class="btn ghost" data-brand="${esc(it.brand_id)}">About brand</button>
        <button class="btn ghost" data-story="${esc(it.id)}">${icon.story} Share to Story</button>
      </div>
      <dl class="facts">
        ${it.release_date ? `<dt>Release</dt><dd>${esc(pretty(it.release_date))}</dd>` : ''}
        ${it.sizes_available ? `<dt>Sizes</dt><dd>${esc(it.sizes_available)}</dd>` : ''}
        ${(it.materials || []).length ? `<dt>Materials</dt><dd>${esc(it.materials.join(', '))}</dd>` : ''}
        ${it.category ? `<dt>Category</dt><dd>${esc(it.category)}</dd>` : ''}
        <dt>Confidence</dt><dd>${esc(conf[0])} <span class="meta">· ${esc(conf[1])}</span></dd>
      </dl>
      ${priceHistoryHtml(it)}
      ${it.summary ? `<p>${esc(it.summary)}</p>` : ''}
      <div class="panel"><h4>Score breakdown</h4>
        ${scoreBar('Article count', `${m.article_count || 0} articles · ${m.unique_publishers || 0} outlets`, m.article_count_score || 0)}
        ${scoreBar('Share of voice', `${(m.share_of_voice_score || 0).toFixed(1)} / 100`, m.share_of_voice_score || 0)}
        ${scoreBar('Searchability', `${(m.searchability_score || 0).toFixed(1)} / 100`, m.searchability_score || 0)}
        ${scoreBar('Composite hot score', `${(m.hot_score || 0).toFixed(1)} / 100`, m.hot_score || 0, true)}
        <button class="link" data-why>How is this scored?</button>
        <div class="explain" id="why" hidden>The hot score (0–100) measures buzz, not quality. It adds up four things:
• Article count — up to 35 pts: how many different sites wrote about it (8 or more = full).
• Share of voice — up to 30 pts: more outlets than other shoes, the brand's own site confirms it, and more mentions this week than earlier this month.
• Searchability — up to 20 pts: people google this exact model, and headlines use its exact name.
• Freshness — up to 15 pts: out (or coming) in the last 2 weeks = full; older drops get less.
Each bar above shows its own 0–100 score before it's scaled to those points.</div>
      </div>
      ${it.sources.length ? `<div class="panel"><h4>Sources</h4><div class="srclist">${it.sources.map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title || s.url)}<small>${esc(s.publisher || '')}${s.published_at ? ` · ${esc(pretty(s.published_at))}` : ''}${String(s.kind).toLowerCase() === 'official' ? ' · official' : ''}</small></a>`).join('')}</div></div>` : ''}
    </div>`;
}
function brandHtml(id) {
  const b = brandInfo(id);
  if (!b) return null;
  const cards = sortItems(D.search.filter((i) => i.brand_id === id), 'newest');
  const news = D.allNews.filter((n) => n.brand_id === id);
  const g = D.guide.brands.find((x) => x.id === id);
  const ig = b.instagram_url || ((b.social_handles || [])[0] ? `https://www.instagram.com/${String(b.social_handles[0]).replace('@', '')}` : null);
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">${esc(b.short_name || b.name)}</div></div>
    <div class="inner">
      <div class="row" style="gap:14px;margin-bottom:8px">${logoHtml(id, b.short_name || b.name, true)}
        <div><h1 style="margin:0">${esc(b.short_name || b.name)}</h1>
        <div class="meta">${b.rank ? `<span class="tag acid">#${b.rank} TOP 100</span>` : '<span class="tag dark">VERIFIED LOCAL</span>'}${b.owner_added ? '<span class="tag PROMO">OWNER-ADDED</span>' : b.suggested ? '<span class="tag EVENT">NEWLY ADDED</span>' : ''}${b.tier ? `<span>Tier ${b.tier}</span>` : ''}${b.city ? `<span>${esc(b.city)}</span>` : ''}${b.category ? `<span>${esc(b.category)}</span>` : ''}</div></div></div>
      <div class="row" style="margin:12px 0">
        ${b.official_url ? `<a class="btn small" href="${esc(b.official_url)}" target="_blank" rel="noopener">${icon.ext} Website</a>` : ''}
        ${ig ? `<a class="btn small ghost" href="${esc(ig)}" target="_blank" rel="noopener">Instagram</a>` : ''}
        <button class="btn small ghost" data-brand-radar="${esc(id)}">Only this brand on Radar</button>
      </div>
      ${g ? `<h2>Big sizes</h2>${guideCard(g)}` : ''}
      <h2>Cards · last 90 days (${cards.length})</h2>
      ${cards.length ? `<div class="grid">${cards.map((i) => card(i)).join('')}</div>` : empty('No cards yet', 'New releases, rumors and promos from this brand will show up here.')}
      ${news.length ? `<h2>Events & deals (${news.length})</h2><div class="grid">${news.map(newsCard).join('')}</div>` : ''}
    </div>`;
}
function rulesHtml() {
  const rules = [
    ['Who can be in it', 'Only footwear brands made or founded in Indonesia. Origin is checked before a brand is listed.'],
    ['Starting order', 'The list Pakai Jalan launched with in December 2026.'],
    ['Every 24th of the month', 'Each brand gets an activity score from the last 90 days: news articles about it (trusted media count more), new products in its official store, and events or activations it runs.'],
    ['How the new rank is set', "Last month's rank counts most (#1 = 1.00 … #100 = 0.01). Activity adds up to 0.25 on top, compared with all local brands. So a busy brand can climb about 25 places in a month, and a quiet one slips."],
    ['Joining the list', 'A brand outside the Top 100 gets in when its score beats a quiet brand near the bottom. It needs coverage from at least 2 different sources, and at most 10 new brands join per month.'],
    ['Leaving the list', 'Brands that drop out are still tracked on Radar and in Other Local.'],
    ['Tiers', '#1–20 Tier 1 · #21–40 Tier 2 · #41–60 Tier 3 · #61–80 Tier 4 · #81–100 Tier 5.'],
    ['Marks', '▲/▼ = places moved at the last re-rank · NEW IN TOP 100 = joined at the last re-rank.'],
    ['What a rank is not', 'Not a review of quality or price, and not paid: no brand pays to be listed or ranked.'],
  ];
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">How the Top 100 is ranked</div></div>
    <div class="inner">${rules.map(([t, d]) => `<p class="rule"><b>${esc(t)}</b><span>${esc(d)}</span></p>`).join('')}</div>`;
}
function savedHtml() {
  const m = savedMap();
  const list = Object.values(m).sort((a, b) => (b.saved_at || 0) - (a.saved_at || 0)).map((s) => findItemLive(s.id) || prepItem(s));
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">Saved (${list.length})</div></div>
    <div class="inner">${list.length ? `<div class="grid">${list.map((i) => card(i)).join('')}</div>` : empty('Nothing saved yet', 'Tap the bookmark on any card. Saved cards stay on this device.')}</div>`;
}
const findItemLive = (id) => D.all.find((i) => i.id === id) || D.archiveItems.find((i) => i.id === id);
function alertsHtml() {
  const c = alertCfg();
  const matches = alertActive(c) ? sortItems(D.all.filter((i) => alertMatches(i, c)), 'newest') : [];
  const fresh = new Set(newAlerts.map((i) => i.id));
  const euChips = [];
  for (let v = 38; v <= 50; v += 1) euChips.push(v);
  const canNotify = 'Notification' in window;
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">Size alerts</div></div>
    <div class="inner">
      <p class="sub">Pick your sizes. At each update (07:00 and 19:00 WIB, or when you tap Update) new cards that list them are marked here and on the bell.</p>
      <label class="row" style="margin:8px 0 14px"><input type="checkbox" id="al-on" ${c.enabled ? 'checked' : ''}> <b>Alerts on</b></label>
      <h4>EU sizes</h4>
      <div class="alertsizes">${euChips.map((v) => `<button class="chip ${c.eu.includes(v) ? 'on' : ''}" data-al-eu="${v}">EU ${v}</button>`).join('')}</div>
      <h4>Foot length (cm)</h4>
      <div class="alertsizes">${c.cm.map((v) => `<button class="chip on" data-al-cm-rm="${v}">${v} cm ✕</button>`).join('')}
        <input type="number" id="al-cm" min="20" max="36" step="0.5" placeholder="e.g. 30.5" style="width:110px"><button class="btn small ghost" data-al-cm-add>Add</button></div>
      ${canNotify ? `<p class="sub">${Notification.permission === 'granted' ? 'Notifications are on for this device (while the app is open).' : '<button class="btn small ghost" data-notify>Allow notifications</button> On iPhone this works after adding Pakai Jalan to the Home Screen.'}</p>` : ''}
      <h2>${matches.length} card${matches.length === 1 ? '' : 's'} in your sizes${fresh.size ? ` · ${fresh.size} new` : ''}</h2>
      ${matches.length ? `<div class="grid">${matches.map((i) => card(i)).join('')}</div>` : empty(alertActive(c) ? 'No cards in your sizes right now' : 'Turn alerts on and pick a size', '')}
    </div>`;
}
function installHtml() {
  return `<div class="bar"><button class="icon-btn" data-close aria-label="Back">${icon.back}</button><div class="ttl">Add to your Home Screen</div></div>
    <div class="inner">
      <div class="install"><img src="icons/icon-192.png" width="56" height="56" alt=""><div><b>Pakai Jalan</b><div class="meta">Opens full-screen like an app, with its own icon.</div></div></div>
      <h2>iPhone / iPad</h2><p>Open this page in <b>Safari</b> → tap <b>Share</b> (square with arrow) → <b>Add to Home Screen</b> → <b>Add</b>.</p>
      <h2>Mac</h2><p><b>Safari</b>: File → <b>Add to Dock</b>. <b>Chrome</b>: the install icon at the right of the address bar, or ⋮ → Cast, save and share → <b>Install page as app</b>.</p>
      <h2>Android</h2><p>Use the Pakai Jalan app, or Chrome ⋮ → <b>Add to Home screen</b>.</p>
    </div>`;
}
function installBanner() {
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  if (standalone || store.get('installSeen', false)) return '';
  return `<div class="banner"><strong>Use it like an app</strong>Add Pakai Jalan to your Home Screen or Dock. <button class="link" data-go="#/install">How</button> · <button class="link" data-install-dismiss>Hide</button></div>`;
}

function openSheet(html) {
  const sh = $('#sheet');
  sh.innerHTML = html;
  sh.hidden = false;
  sh.scrollTop = 0;
  sh.className = 'sheet';
  document.body.style.overflow = 'hidden';
}
function closeSheetUi() {
  const sh = $('#sheet');
  sh.hidden = true;
  sh.innerHTML = '';
  document.body.style.overflow = '';
}
function closeSheet() {
  if (history.state && history.state.pj) history.back();
  else { history.replaceState(null, '', `#/${ui.tab}`); route(); }
}

/* ---------- Share & Story ---------- */
const shareUrl = (id) => `${location.origin}${location.pathname}#/item/${encodeURIComponent(id)}`;
async function shareItem(id) {
  const it = findItem(id);
  if (!it) return;
  const data = { title: it.headline, text: `[${it.tag}] ${it.headline}${it.price_idr ? ` · ${it.price_idr}` : ''} — via Pakai Jalan`, url: shareUrl(id) };
  try {
    if (navigator.share) { await navigator.share(data); return; }
    await navigator.clipboard.writeText(`${data.text}\n${data.url}`);
    toast('Link copied');
  } catch { /* cancelled */ }
}
function loadImg(src, cors) {
  return new Promise((res) => {
    const im = new Image();
    if (cors) im.crossOrigin = 'anonymous';
    im.onload = () => res(im);
    im.onerror = () => res(null);
    im.src = src;
  });
}
function rrect(ctx, x, y, w, h, r) {
  if (ctx.roundRect) { ctx.roundRect(x, y, w, h, r); return; }
  ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}
function wrap(ctx, text, x, y, maxW, lh, maxLines) {
  const words = String(text).split(' ');
  let line = '', lines = [];
  for (const w of words) {
    const t = line ? `${line} ${w}` : w;
    if (ctx.measureText(t).width > maxW && line) { lines.push(line); line = w; } else line = t;
  }
  if (line) lines.push(line);
  if (lines.length > maxLines) { lines = lines.slice(0, maxLines); lines[maxLines - 1] += '…'; }
  lines.forEach((l, i) => ctx.fillText(l, x, y + i * lh));
  return y + lines.length * lh;
}
async function storyImage(it) {
  const W = 1080, H = 1920;
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#0B0B0C'; ctx.fillRect(0, 0, W, H);
  const pic = it.images[0];
  // photos come from other sites: a free image proxy adds the CORS header so the canvas can be saved
  const photo = pic ? await loadImg(`https://images.weserv.nl/?url=${encodeURIComponent(pic.replace(/^https?:\/\//, ''))}&w=1080&h=1200&fit=cover&output=jpg`, true) : null;
  if (photo) {
    ctx.save();
    ctx.beginPath(); rrect(ctx, 60, 160, 960, 1000, 48); ctx.clip();
    const r = Math.max(960 / photo.width, 1000 / photo.height);
    ctx.drawImage(photo, 60 + (960 - photo.width * r) / 2, 160 + (1000 - photo.height * r) / 2, photo.width * r, photo.height * r);
    ctx.restore();
  } else {
    ctx.strokeStyle = '#2C2C30'; ctx.lineWidth = 4;
    for (let i = 1; i <= 4; i++) { ctx.beginPath(); ctx.arc(540, 660, i * 110, 0, Math.PI * 2); ctx.stroke(); }
  }
  const tagColors = { RELEASED: ['#34D399', '#0B3B2B'], RUMOR: ['#FF7A70', '#4A1A17'], PROMO: ['#FF4D8D', '#4A1028'] }[it.tag];
  ctx.font = '800 40px ui-monospace, Menlo, monospace';
  const tw = ctx.measureText(it.tag).width + 48;
  ctx.fillStyle = tagColors[1]; ctx.beginPath(); rrect(ctx, 60, 1210, tw, 72, 16); ctx.fill();
  ctx.fillStyle = tagColors[0]; ctx.fillText(it.tag, 84, 1260);
  ctx.fillStyle = '#F7F5EE'; ctx.font = '800 82px -apple-system, Helvetica, Arial, sans-serif';
  let y = wrap(ctx, it.headline, 60, 1390, 960, 92, 3);
  ctx.fillStyle = '#A3A29B'; ctx.font = '600 40px -apple-system, Helvetica, Arial, sans-serif';
  ctx.fillText(statusLine(it), 60, y + 10);
  if (it.price_idr) { ctx.fillStyle = '#D7FF1F'; ctx.font = '800 64px -apple-system, Helvetica, Arial, sans-serif'; ctx.fillText(it.price_idr, 60, y + 100); }
  const mark = await loadImg('icons/icon-192.png', false);
  if (mark) ctx.drawImage(mark, 60, 1760, 96, 96);
  ctx.fillStyle = '#F7F5EE'; ctx.font = '800 48px -apple-system, Helvetica, Arial, sans-serif';
  ctx.fillText('Pakai Jalan', 176, 1822);
  ctx.fillStyle = '#A3A29B'; ctx.font = '500 30px -apple-system, Helvetica, Arial, sans-serif';
  ctx.fillText('Local footwear radar', 176, 1858);
  return new Promise((res) => c.toBlob(res, 'image/png'));
}
async function shareStory(id) {
  const it = findItem(id);
  if (!it) return;
  toast('Making your Story image…');
  try {
    const blob = await storyImage(it);
    const file = new File([blob], `pakai-jalan-${it.id}.png`, { type: 'image/png' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({ files: [file], title: it.headline });
      return;
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = file.name;
    a.click();
    toast('Image saved · post it to your Instagram Story');
  } catch (e) {
    if (e?.name !== 'AbortError') toast('Could not make the image on this browser');
  }
}

/* ---------- routing ---------- */
let lastHash = null;
function route() {
  if (location.hash === lastHash) return;
  lastHash = location.hash;
  const h = decodeURIComponent(location.hash.replace(/^#\/?/, ''));
  const [kind, ...rest] = h.split('/');
  const arg = rest.join('/');
  if (VIEWS[kind] || !kind) {
    const tab = kind || ui.tab;
    closeSheetUi();
    if (tab !== ui.tab || !$('#main .grid, #main .list, #main h1')) { ui.tab = tab; renderMain(); window.scrollTo(0, 0); }
    document.querySelectorAll('#tabs a').forEach((a) => a.classList.toggle('on', a.dataset.tab === ui.tab));
    return;
  }
  if (!$('#main h1')) renderMain();
  let html = null;
  if (kind === 'item') { const it = findItem(arg); html = it ? detailHtml(it) : null; }
  else if (kind === 'brand') html = brandHtml(arg);
  else if (kind === 'rules') html = rulesHtml();
  else if (kind === 'saved') html = savedHtml();
  else if (kind === 'alerts') { html = alertsHtml(); }
  else if (kind === 'install') { html = installHtml(); store.set('installSeen', true); }
  if (!html) { toast('That card is no longer available'); history.replaceState(null, '', `#/${ui.tab}`); lastHash = null; route(); return; }
  openSheet(html);
  if (kind === 'alerts' && newAlerts.length) setTimeout(markAlertsSeen, 1500);
}
function go(hash) {
  history.pushState({ pj: 1 }, '', hash);
  route();
}

/* ---------- events ---------- */
document.addEventListener('click', (e) => {
  const t = e.target.closest('button, [data-open], [data-brand], a[data-tab]');
  if (!t) return;
  const d = t.dataset;
  if (d.share) { e.stopPropagation(); shareItem(d.share); return; }
  if (d.save) { e.stopPropagation(); toggleSave(d.save); return; }
  if (d.story) { shareStory(d.story); return; }
  if (d.close !== undefined) { closeSheet(); return; }
  if (d.openItem) { go(`#/item/${encodeURIComponent(d.openItem)}`); return; }
  if (d.open) { go(`#/item/${encodeURIComponent(d.open)}`); return; }
  if (d.brand) { e.stopPropagation(); go(`#/brand/${encodeURIComponent(d.brand)}`); return; }
  if (d.go) { go(d.go); return; }
  if (d.q !== undefined) { ui.q = d.q; ui.tab = 'search'; history.pushState(null, '', '#/search'); lastHash = location.hash; closeSheetUi(); renderMain(); window.scrollTo(0, 0); return; }
  if (d.page !== undefined) { pages[d.pkey] = Number(d.page); renderMain(); window.scrollTo(0, 0); return; }
  if (d.section) { ui.section = d.section; saveUi(); renderMain(true); return; }
  if (d.scope) { ui.scope = d.scope; saveUi(); renderMain(true); return; }
  if (d.cat) { ui.cat = d.cat; saveUi(); renderMain(true); return; }
  if (d.status) { ui.status = d.status; saveUi(); renderMain(true); return; }
  if (d.sortToggle !== undefined) { ui.sort = ui.sort === 'hot' ? 'newest' : 'hot'; saveUi(); renderMain(true); return; }
  if (d.clearBrand !== undefined) { ui.brand = null; renderMain(); return; }
  if (d.brandRadar) { ui.brand = d.brandRadar; ui.section = 'releases'; ui.tab = 'radar'; history.pushState(null, '', '#/radar'); lastHash = location.hash; closeSheetUi(); renderMain(); window.scrollTo(0, 0); return; }
  if (d.otherSort !== undefined) { ui.otherSort = ui.otherSort === 'hot' ? 'newest' : 'hot'; saveUi(); renderMain(true); return; }
  if (d.dirAct) { ui.dirAct = d.dirAct; renderMain(true); return; }
  if (d.dirTier !== undefined) { ui.dirTier = Number(d.dirTier); renderMain(true); return; }
  if (d.dirCat !== undefined) { ui.dirCat = d.dirCat; renderMain(true); return; }
  if (d.bigMode) { ui.bigMode = d.bigMode; saveUi(); renderMain(true); return; }
  if (d.bigMin) { ui.bigMin = Number(d.bigMin); saveUi(); renderMain(true); return; }
  if (d.bigSort !== undefined) { ui.bigSort = ui.bigSort === 'hot' ? 'newest' : 'hot'; saveUi(); renderMain(true); return; }
  if (d.bigGroup) { ui.bigGroup = d.bigGroup; renderMain(true); return; }
  if (d.qtag) { ui.qTag = d.qtag; renderMain(true); return; }
  if (d.why !== undefined) { const w = $('#why'); w.hidden = !w.hidden; t.textContent = w.hidden ? 'How is this scored?' : "Hide how it's scored"; return; }
  if (d.installDismiss !== undefined) { store.set('installSeen', true); renderMain(true); return; }
  if (d.alertCm) { const c = alertCfg(); const v = Number(d.alertCm); if (!c.cm.includes(v)) c.cm.push(v); c.enabled = true; saveAlerts(c); toast(`Alerts on for ${v} cm`); return; }
  if (d.alEu) { const c = alertCfg(); const v = Number(d.alEu); c.eu = c.eu.includes(v) ? c.eu.filter((x) => x !== v) : [...c.eu, v].sort((a, b) => a - b); if (c.eu.length) c.enabled = true; saveAlerts(c); openSheet(alertsHtml()); return; }
  if (d.alCmRm) { const c = alertCfg(); c.cm = c.cm.filter((x) => x !== Number(d.alCmRm)); saveAlerts(c); openSheet(alertsHtml()); return; }
  if (d.alCmAdd !== undefined) { const v = Math.round(parseFloat($('#al-cm').value) * 2) / 2; if (v >= 20 && v <= 36) { const c = alertCfg(); if (!c.cm.includes(v)) c.cm.push(v); c.enabled = true; saveAlerts(c); openSheet(alertsHtml()); } else toast('Enter a foot length between 20 and 36 cm'); return; }
  if (d.notify !== undefined) { Notification.requestPermission().then(() => openSheet(alertsHtml())); return; }
});
function saveAlerts(c) {
  store.set('alerts', c);
  store.set('alertSeen', D.all.map((i) => i.id)); // only cards that arrive after this count as new
  checkAlerts();
}
document.addEventListener('change', (e) => {
  if (e.target.id === 'al-on') { const c = alertCfg(); c.enabled = e.target.checked; saveAlerts(c); openSheet(alertsHtml()); }
  if (e.target.id === 'foot-cm') renderMain(true);
});
let qTimer;
document.addEventListener('input', (e) => {
  if (e.target.id === 'q') { ui.q = e.target.value; clearTimeout(qTimer); qTimer = setTimeout(rerenderResults, 160); }
  if (e.target.id === 'dir-q') {
    ui.dirQ = e.target.value;
    clearTimeout(qTimer);
    qTimer = setTimeout(() => { const pos = e.target.selectionStart; renderMain(true); const i = $('#dir-q'); i.focus(); i.setSelectionRange(pos, pos); }, 200);
  }
  if (e.target.id === 'foot-cm') {
    const v = Number(e.target.value);
    store.set('footCm', v);
    $('#foot-wrap').innerHTML = footSvg(v);
    $('#foot-read').textContent = v.toFixed(1);
    $('#foot-eu').textContent = fmtNum(estimateEu(v));
  }
});
$('#btn-update').addEventListener('click', manualUpdate);
$('#btn-saved').addEventListener('click', () => go('#/saved'));
$('#btn-alerts').addEventListener('click', () => go('#/alerts'));
window.addEventListener('hashchange', route);
window.addEventListener('popstate', route);
document.addEventListener('visibilitychange', async () => {
  // reopened after 07:00/19:00 → automatic update, like the app's schedule
  if (document.visibilityState === 'visible' && D && store.get('fetchedAt', 0) < lastAutoSlot()) {
    try { await loadData(); renderMain(true); } catch { /* keep what we have */ }
  }
});

/* ---------- start ---------- */
(async function start() {
  try {
    await loadData();
  } catch {
    $('#main').innerHTML = `<div class="empty"><b>Can't reach the feed</b>Check your connection and reload.<br><br><button class="btn" onclick="location.reload()">Reload</button></div>`;
    return;
  }
  const h = location.hash.replace(/^#\/?/, '').split('/')[0];
  if (VIEWS[h]) ui.tab = h;
  renderMain();
  updateBadges();
  if (location.hash && !VIEWS[h]) route();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
})();
