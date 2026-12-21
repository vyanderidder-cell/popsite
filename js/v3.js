/* Devanture V3 — film Blender piloté par le défilement + couche éditoriale animée. */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
const body = document.body;

/* ---------------- titres découpés en lignes ---------------- */
$$('[data-lines]').forEach(el => {
  const parts = el.innerHTML.split(/<br\s*\/?>/i);
  el.innerHTML = parts.map((p, i) => `<span class="ln"><span style="--d:${i}">${p.trim()}</span></span>`).join('');
});

/* ---------------- texte qui se décode ---------------- */
const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#%&/<>*+=';
function scramble(el, dur = 900) {
  if (reduce) return;
  const final = el.dataset.final || (el.dataset.final = el.textContent);
  const t0 = performance.now();
  (function tick(t) {
    const k = clamp((t - t0) / dur, 0, 1);
    const n = Math.floor(final.length * k);
    let s = final.slice(0, n);
    for (let i = n; i < final.length; i++) s += final[i] === ' ' ? ' ' : GLYPHS[(Math.random() * GLYPHS.length) | 0];
    el.textContent = s;
    if (k < 1) requestAnimationFrame(tick);
  })(t0);
}

/* ---------------- chargement du film + ouverture ---------------- */
const video = $('#film');
const small = Math.min(innerWidth, innerHeight) < 700 || (navigator.connection && navigator.connection.saveData);
const SRC = video ? ((small ? video.dataset.srcM : video.dataset.src) || 'assets/video/voyage.mp4') : null;
const pctEl = $('#pct'), barEl = $('#bar');
let shownPct = 0, realPct = 0;
function paintPct() {
  shownPct = lerp(shownPct, realPct, 0.12);
  if (pctEl) pctEl.textContent = String(Math.round(shownPct * 100)).padStart(3, '0');
  if (barEl) barEl.style.transform = `scaleX(${shownPct})`;
  if (shownPct < 0.999 || realPct < 1) requestAnimationFrame(paintPct);
}
requestAnimationFrame(paintPct);
$$('.intro [data-scramble]').forEach(el => scramble(el, 1400));

let seen = false;
try { seen = sessionStorage.getItem('dv-seen') === '1'; sessionStorage.setItem('dv-seen', '1'); } catch (e) { }
let entered = false;
function enter(ok) {
  if (entered) return; entered = true;
  realPct = 1;
  body.classList.toggle('no-film', !ok);
  body.classList.add('opening');
  setTimeout(() => {
    body.classList.remove('is-loading'); body.classList.add('ready');
    $('#sr-load').textContent = 'Page chargée';
    $('.hero [data-lines]').classList.add('in');
    $$('.hero [data-scramble], .frame [data-scramble]').forEach(el => scramble(el));
    measure();
  }, reduce ? 0 : 700);
}
const skip = $('#intro-skip');
setTimeout(() => { if (!entered && skip) skip.hidden = false; }, 2500);
if (skip) skip.addEventListener('click', () => enter(!!video.src));
// jamais plus de 6 s d'attente : on entre avec l'affiche, le film arrive en fond
setTimeout(() => { if (!entered) { if (video && !video.src && SRC) video.src = SRC; enter(true); } }, 6000);

async function loadFilm() {
  const minTime = new Promise(r => setTimeout(r, (reduce || seen) ? 300 : 1800));
  let ok = false;
  if (video && SRC) {
    try {
      const res = await fetch(SRC);
      if (!res.ok || !res.body) throw new Error('film');
      const total = +res.headers.get('content-length') || 0;
      const reader = res.body.getReader();
      const parts = []; let got = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        parts.push(value); got += value.length;
        if (total) realPct = Math.min(0.97, got / total);
      }
      const blobUrl = URL.createObjectURL(new Blob(parts, { type: 'video/mp4' }));
      const keep = video.currentTime || 0;
      video.src = blobUrl;
      if (keep) video.addEventListener('loadedmetadata', () => { video.currentTime = keep; }, { once: true });
    } catch (e) { if (!video.src) video.src = SRC; }
    video.muted = true; video.playsInline = true;
    await new Promise(r => { if (video.readyState >= 2) r(); else { video.addEventListener('loadeddata', r, { once: true }); setTimeout(r, 6000); } });
    try { await video.play(); video.pause(); } catch (e) { }
    ok = true;
  }
  await minTime;
  realPct = 1;
  await new Promise(r => setTimeout(r, (reduce || seen) ? 0 : 650));
  enter(ok);
}

/* ---------------- défilement -> temps du film ---------------- */
const voyage = $('#voyage');
let start = 0, span = 1, target = 0, shown = 0, vel = 0;
function measure() {
  start = voyage.getBoundingClientRect().top + scrollY;
  span = Math.max(1, voyage.offsetHeight - innerHeight);
  hsMeasure();
  onScroll();
}
function onScroll() {
  target = clamp((scrollY - start) / span, 0, 1);
  body.classList.toggle('scrolled', scrollY > 40);
  body.classList.toggle('in-film', scrollY < start + span - innerHeight * 0.3 && scrollY > innerHeight * 0.4);
  hsUpdate();
}
addEventListener('scroll', onScroll, { passive: true });
addEventListener('resize', measure);

const chapters = $$('[data-at]').map(el => {
  const [a, b] = el.dataset.at.split(',').map(Number);
  return { el, a, b, title: el.querySelector('[data-lines]'), seen: false };
});
const idxLinks = $$('.index a');
const hudP = $('#hud-p'), hudN = $('#hud-n'), idxFill = $('#index-fill');

function frame() {
  const prev = shown;
  shown = reduce ? target : lerp(shown, target, 0.08);
  if (Math.abs(target - shown) < 0.0003) shown = target;
  vel = lerp(vel, (shown - prev) * 60, 0.2);
  if (video && video.duration && !video.seeking) {
    const t = shown * (video.duration - 0.05);
    if (Math.abs(video.currentTime - t) > 0.008) video.currentTime = t;
  }
  body.style.setProperty('--speed', Math.min(1, Math.abs(vel) * 9).toFixed(3));
  let active = -1;
  chapters.forEach((c, i) => {
    const fi = c.a <= 0 ? 1 : clamp((shown - c.a) / 0.035, 0, 1);
    const fo = c.b >= 1 ? 1 - clamp((scrollY - start - span) / (innerHeight * 0.4), 0, 1) : clamp((c.b - shown) / 0.035, 0, 1);
    const v = Math.min(fi, fo);
    c.el.style.setProperty('--v', v.toFixed(3));
    const on = v > 0.5;
    c.el.classList.toggle('on', on);
    c.el.classList.toggle('off', v < 0.02 && !(c.a <= 0 && !body.classList.contains('ready')));
    if (on && c.title && !c.title.classList.contains('in')) c.title.classList.add('in');
    if (!on && v < 0.02 && c.title && c.a > 0) c.title.classList.remove('in');
    if (on && i > 0) active = i - 1;
  });
  idxLinks.forEach((a, i) => a.classList.toggle('on', i === active));
  if (idxFill) idxFill.style.transform = `scaleY(${clamp((shown - 0.12) / 0.86, 0, 1)})`;
  if (hudP) hudP.textContent = String(Math.round(shown * 100)).padStart(3, '0');
  if (hudN) hudN.textContent = String(Math.round(clamp((shown - 0.1) / 0.3, 0, 1) * 23)).padStart(2, '0');
  requestAnimationFrame(frame);
}

/* ---------------- méthode horizontale ---------------- */
const hs = $('.hscroll'), track = $('#hs-track'), hsFill = $('#hs-fill');
let hsTop = 0, hsLen = 1, hsMax = 0;
function hsMeasure() {
  if (!hs) return;
  hsTop = hs.getBoundingClientRect().top + scrollY;
  hsLen = Math.max(1, hs.offsetHeight - innerHeight);
  hsMax = Math.max(0, track.scrollWidth - innerWidth);
}
function hsUpdate() {
  if (!hs) return;
  const k = clamp((scrollY - hsTop) / hsLen, 0, 1);
  track.style.transform = `translate3d(${-k * hsMax}px,0,0)`;
  if (hsFill) hsFill.style.transform = `scaleX(${k})`;
}

/* ---------------- apparitions + compteurs ---------------- */
function countUp(el) {
  const to = +el.dataset.to, t0 = performance.now(), d = 1600;
  (function tick(t) {
    const k = clamp((t - t0) / d, 0, 1), e = 1 - Math.pow(1 - k, 4);
    el.textContent = Math.round(to * e);
    if (k < 1) requestAnimationFrame(tick);
  })(t0);
}
function typeOut(el) {
  const txt = el.dataset.full || (el.dataset.full = el.textContent);
  if (reduce) { el.textContent = txt; return; }
  el.textContent = ''; let i = 0;
  (function step() { el.textContent = txt.slice(0, i); i += 2; if (i <= txt.length + 1) setTimeout(step, 14); })();
}
const io = new IntersectionObserver(es => es.forEach(e => {
  if (!e.isIntersecting) return;
  const el = e.target;
  el.classList.add('in');
  if (el.classList.contains('count')) countUp(el);
  if (el.matches('[data-type]')) typeOut(el);
  if (el.matches('[data-scramble]')) scramble(el);
  io.unobserve(el);
}), { rootMargin: '0px 0px -12% 0px' });
$$('.after [data-lines], .rv, .count, [data-type], .after [data-scramble]').forEach(el => io.observe(el));

/* ---------------- curseur + boutons magnétiques ---------------- */
if (fine && !reduce) {
  const c = $('#cursor'), lab = $('#cursor-label');
  let x = innerWidth / 2, y = innerHeight / 2, cx = x, cy = y;
  addEventListener('pointermove', e => { x = e.clientX; y = e.clientY; c.classList.add('on'); }, { passive: true });
  document.addEventListener('pointerover', e => {
    const t = e.target.closest('a,button,summary,.tab,input');
    c.classList.toggle('big', !!t && !t.matches('input'));
    lab.textContent = t ? (t.dataset.cursor || '') : '';
  });
  (function loop() { cx = lerp(cx, x, 0.2); cy = lerp(cy, y, 0.2); c.style.transform = `translate3d(${cx}px,${cy}px,0)`; requestAnimationFrame(loop); })();
  $$('.magnet').forEach(m => {
    m.addEventListener('pointermove', e => {
      const r = m.getBoundingClientRect();
      const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
      m.style.transform = `translate(${dx * 0.25}px,${dy * 0.3}px)`;
    });
    m.addEventListener('pointerleave', () => { m.style.transition = 'transform .7s cubic-bezier(.16,1,.3,1)'; m.style.transform = ''; setTimeout(() => { m.style.transition = ''; }, 700); });
  });
  $$('.tilt, .tilt-soft').forEach(t => {
    const amp = t.classList.contains('tilt-soft') ? 4 : 10;
    const g = t.querySelector('.glare');
    t.addEventListener('pointermove', e => {
      const r = t.getBoundingClientRect(), px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
      t.style.transform = `perspective(900px) rotateX(${(0.5 - py) * amp}deg) rotateY(${(px - 0.5) * amp}deg)`;
      if (g) { g.style.setProperty('--gx', px * 100 + '%'); g.style.setProperty('--gy', py * 100 + '%'); }
    });
    t.addEventListener('pointerleave', () => { t.style.transform = ''; });
  });
  $$('.plan').forEach(p => p.addEventListener('pointermove', e => {
    const r = p.getBoundingClientRect();
    p.style.setProperty('--mx', (e.clientX - r.left) + 'px'); p.style.setProperty('--my', (e.clientY - r.top) + 'px');
  }));
}

/* ---------------- grain ---------------- */
(function grain() {
  const c = $('#grain'); if (!c || reduce) return;
  const g = c.getContext('2d'), S = 180; c.width = c.height = S;
  const frames = [];
  for (let f = 0; f < 6; f++) {
    const img = g.createImageData(S, S);
    for (let i = 0; i < img.data.length; i += 4) { const v = Math.random() * 255; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 20; }
    frames.push(img);
  }
  let i = 0; setInterval(() => g.putImageData(frames[i = (i + 1) % frames.length], 0, 0), 70);
})();

/* ---------------- horloge du viseur ---------------- */
(function clock() {
  const el = $('#clock'); if (!el) return;
  const pad = n => String(n).padStart(2, '0');
  setInterval(() => { const d = new Date(); el.textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())} — HEURE BLEUE`; }, 1000);
})();

/* ---------------- menu plein écran ---------------- */
const burger = $('#burger'), menu = $('#menu');
function setMenu(open) {
  burger.setAttribute('aria-expanded', open);
  if (open) { menu.hidden = false; requestAnimationFrame(() => menu.classList.add('open')); body.style.overflow = 'hidden'; }
  else { menu.classList.remove('open'); body.style.overflow = ''; setTimeout(() => { if (!menu.classList.contains('open')) menu.hidden = true; }, 900); }
}
burger.addEventListener('click', () => setMenu(burger.getAttribute('aria-expanded') !== 'true'));
menu.addEventListener('click', e => { if (e.target.closest('a')) setMenu(false); });
addEventListener('keydown', e => { if (e.key === 'Escape' && !menu.hidden) setMenu(false); });

/* ---------------- onglets de l'outil ---------------- */
const tabs = $$('.window .tab'), ink = $('#tab-ink');
function placeInk(tb) { if (ink && tb) { ink.style.width = tb.offsetWidth + 'px'; ink.style.transform = `translateX(${tb.offsetLeft}px)`; } }
function pick(tb) {
  tabs.forEach(x => { const on = x === tb; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; document.getElementById(x.getAttribute('aria-controls')).hidden = !on; });
  placeInk(tb);
}
tabs.forEach(tb => tb.addEventListener('click', () => pick(tb)));
tabs.forEach((tb, i) => tb.addEventListener('keydown', e => {
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]; pick(n); n.focus(); }
}));
addEventListener('load', () => placeInk(tabs.find(t => t.getAttribute('aria-selected') === 'true')));
if (document.fonts) document.fonts.ready.then(() => { placeInk(tabs.find(t => t.getAttribute('aria-selected') === 'true')); measure(); });

/* ---------------- copier le prompt ---------------- */
const cp = $('#copy');
if (cp) cp.addEventListener('click', () => {
  const txt = $('#prompt-text').dataset.full || $('#prompt-text').textContent;
  navigator.clipboard?.writeText(txt).then(() => { cp.textContent = 'Copié ✓'; setTimeout(() => { cp.textContent = 'Copier'; }, 1800); }, () => { cp.textContent = 'Sélectionne le texte'; });
});

/* ---------------- formulaires : lancent le vrai radar ---------------- */
$$('form[data-scan]').forEach(f => f.addEventListener('submit', e => {
  e.preventDefault();
  const input = f.querySelector('input'), msg = f.parentElement.querySelector('.scan-msg');
  const v = input.value.trim();
  if (!v) { if (msg) msg.textContent = 'Écris une ville ou un code postal.'; input.focus(); return; }
  if (msg) msg.textContent = '';
  if (window.PopApp) window.PopApp.scan(v); else location.hash = 'radar';
}));

/* ---------------- ancres internes ---------------- */
document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a[href^="#"]'); if (!a) return;
  const id = a.getAttribute('href').slice(1);
  const el = id === 'top' ? document.body : document.getElementById(id);
  if (!el || (id !== 'top' && !$('main').contains(el))) return;
  e.preventDefault();
  let y = id === 'top' ? 0 : el.getBoundingClientRect().top + scrollY;
  if (el.dataset.at) y = start + (parseFloat(el.dataset.at) + 0.04) * span;
  scrollTo({ top: y, behavior: reduce ? 'auto' : 'smooth' });
});

measure();
requestAnimationFrame(frame);
loadFilm();
