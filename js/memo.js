'use strict';

// マーカー・書きこめる付箋（手書きつき）と、栞・付箋・マーカーの端末どうしの同期。
// 宗教サイトの shiori.js と同じ仕組みを、章を切り替えて描き直す対訳アプリ向けに組み直したもの
window.taiyakuMemo = (() => {
  const COLORS = { y: '黄', p: '桃', b: '青' };
  const SYNC_URL = 'api/sync';
  const COLS = ['bm', 'hl', 'notes'];
  // 手書きの座標は欄の幅を1000とした値で持つ。iPad と iPhone で幅が違っても同じ形に描けるようにするため
  const INK_W = 1000;
  const INK_RATIO = 0.45;
  const INK_COLORS = { k: ['黒', '#222'], r: ['赤', '#c0392b'], b: ['青', '#1f5fbf'] };

  // GitHub Pages では同じ住所に別のアプリも並ぶので、保存場所の名前にアプリごとの名前を付ける
  let STORE_KEY = '';
  let SYNC_KEY = '';
  let options = {};
  let page = '';
  let cur = null;
  let allUnits = [];
  let bar = null;
  let pending = null;
  let pushTimer = 0;
  const refreshers = [];

  const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const live = (items) => items.filter((x) => !x.del);
  const plainText = (p) => textNodes(p).map((t) => t.data).join('');

  // 前の版の栞（作品ごとの章と段落の組）は、最初の1回だけこちらへ移す
  function loadStore() {
    const st = readJson(STORE_KEY, null);
    if (st) return st;
    const now = Date.now();
    const bm = Object.entries(options.legacyMarks?.() || {}).flatMap(([book, marks]) => marks.map((m) => markItem(book, m, now)));
    const fresh = { bm, hl: [], notes: [] };
    writeJson(STORE_KEY, fresh);
    return fresh;
  }

  const markItem = (book, m, u) => ({ id: `${book}/${m.ch}/${m.p}`, book, ch: m.ch, p: m.p, ...(u ? { u } : {}) });

  function loadMemo() {
    const st = loadStore();
    return { hl: live(st.hl), notes: live(st.notes) };
  }

  function saveMemo(d) {
    setCol('hl', d.hl);
    setCol('notes', d.notes);
  }

  // 段落の中で印を付けられるのは原文と訳の2つ（段落番号の行は除く）
  function parts(unit) {
    return [...unit.querySelectorAll('.para-en, .para-ja')];
  }

  // 保存はブラウザ設定で使えないこともあるので、失敗しても本文は読めるようにする
  function readJson(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem(key)) || fallback;
    } catch {
      return fallback;
    }
  }

  function writeJson(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // 保存できなくても読書そのものは続けられる
    }
  }

  function sameItem(a, b) {
    const { u: ua, ...ra } = a;
    const { u: ub, ...rb } = b;
    return JSON.stringify(ra) === JSON.stringify(rb);
  }

  // 呼び出し側は「今ある項目の一覧」を渡すだけでよく、変わった物と消えた物はここで見分ける
  function setCol(col, items) {
    const st = loadStore();
    const now = Date.now();
    const prev = new Map(st[col].map((x) => [x.id, x]));
    const next = items.map((x) => {
      const old = prev.get(x.id);
      prev.delete(x.id);
      return old && sameItem(old, x) ? old : { ...x, u: now };
    });
    prev.forEach((x) => next.push(x.del ? x : { id: x.id, del: true, u: now }));
    st[col] = next;
    writeJson(STORE_KEY, st);
    schedulePush();
  }

  function schedulePush() {
    clearTimeout(pushTimer);
    pushTimer = setTimeout(push, 2000);
  }

  async function push(keepalive = false) {
    clearTimeout(pushTimer);
    const meta = readJson(SYNC_KEY, { pushed: 0, pulled: 0 });
    const st = loadStore();
    const items = COLS.flatMap((col) => st[col].filter((x) => x.u > meta.pushed).map((x) => ({ col, ...x })));
    try {
      for (let i = 0; i < items.length; i += 200) {
        const chunk = items.slice(i, i + 200);
        const res = await fetch(SYNC_URL, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ items: chunk }), keepalive,
        });
        if (!res.ok) return;
        const pushed = Math.max(...chunk.map((x) => x.u));
        writeJson(SYNC_KEY, { ...readJson(SYNC_KEY, { pulled: 0 }), pushed });
      }
    } catch {
      // つながらない時は、次に変更したときか次に開いたときに送る
    }
  }

  function mergeRemote(items) {
    const st = loadStore();
    let changed = false;
    items.forEach(({ col, ...x }) => {
      if (!st[col]) return;
      const i = st[col].findIndex((y) => y.id === x.id);
      if (i >= 0 && st[col][i].u >= x.u) return;
      if (i >= 0) st[col][i] = x; else st[col].push(x);
      changed = true;
    });
    if (changed) writeJson(STORE_KEY, st);
    return changed;
  }

  async function pull() {
    const meta = readJson(SYNC_KEY, { pushed: 0, pulled: 0 });
    try {
      const res = await fetch(`${SYNC_URL}?since=${meta.pulled || 0}`, { cache: 'no-store' });
      if (!res.ok || !(res.headers.get('content-type') || '').includes('json')) return false;
      const { items, now } = await res.json();
      const changed = mergeRemote(items);
      writeJson(SYNC_KEY, { ...readJson(SYNC_KEY, { pushed: 0 }), pulled: now });
      return changed;
    } catch {
      return false;
    }
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function textNodes(p) {
    const out = [];
    const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (!walker.currentNode.parentElement.closest('.bm-tool')) out.push(walker.currentNode);
    }
    return out;
  }

  function offsetIn(p, node, offset) {
    const at = document.createRange();
    at.setStart(node, offset);
    let total = 0;
    for (const t of textNodes(p)) {
      if (t === node) return total + offset;
      if (at.comparePoint(t, 0) > 0) return total;
      total += t.data.length;
    }
    return total;
  }

  function wrap(p, s, e, h) {
    let pos = 0;
    for (const t of textNodes(p)) {
      const a = Math.max(s - pos, 0);
      const b = Math.min(e - pos, t.data.length);
      pos += t.data.length;
      if (a >= b) continue;
      let node = a > 0 ? t.splitText(a) : t;
      if (b - a < node.data.length) node.splitText(b - a);
      const mark = el('mark', `hl hl-${h.c}`);
      mark.dataset.id = h.id;
      node.replaceWith(mark);
      mark.append(node);
    }
  }

  function unwrap(id) {
    document.querySelectorAll(`mark[data-id="${id}"]`).forEach((m) => {
      const parent = m.parentNode;
      m.replaceWith(...m.childNodes);
      parent.normalize();
    });
  }

  // 訳を直してページを作り直すと文字の位置がずれるので、ずれていたら同じ文を探し直す
  function paint(h) {
    const unit = allUnits[h.n - 1];
    const p = unit && parts(unit)[h.part];
    if (!p) return;
    const text = plainText(p);
    let s = h.s;
    if (text.slice(h.s, h.e) !== h.text) s = text.indexOf(h.text);
    if (s >= 0) wrap(p, s, s + h.text.length, h);
  }

  function readSelection() {
    const sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return null;
    const r = sel.getRangeAt(0);
    const unit = allUnits.find((u) => u.contains(r.startContainer));
    const p = unit && parts(unit).find((x) => x.contains(r.startContainer));
    if (!p) return null;
    // 段落をまたいで選んだときは、選び始めた段落の終わりまでにする
    const s = offsetIn(p, r.startContainer, r.startOffset);
    const e = p.contains(r.endContainer) ? offsetIn(p, r.endContainer, r.endOffset) : plainText(p).length;
    const text = plainText(p).slice(s, e);
    if (!text.trim()) return null;
    return { n: allUnits.indexOf(unit) + 1, part: parts(unit).indexOf(p), s, e, text };
  }

  function barButton(label, className, onTap) {
    const b = el('button', className, label);
    b.type = 'button';
    b.addEventListener('click', onTap);
    return b;
  }

  function showBar(mode, buttons) {
    bar.dataset.mode = mode;
    bar.replaceChildren(...buttons, barButton('閉じる', '', hideBar));
    bar.hidden = false;
  }

  function hideBar() {
    bar.hidden = true;
    pending = null;
  }

  function showSelectBar() {
    const colors = Object.entries(COLORS).map(([c, label]) => barButton(label, `c-${c}`, () => addHighlight(c)));
    showBar('sel', [...colors, barButton('付箋', '', () => {
      const info = pending;
      getSelection().removeAllRanges();
      hideBar();
      addNote(info.n, info.text);
    })]);
  }

  function showMarkBar(id) {
    const h = loadMemo().hl.find((x) => x.id === id);
    if (!h) return;
    showBar('mark', [
      barButton('付箋', '', () => { hideBar(); addNote(h.n, h.text); }),
      barButton('マーカーを消す', '', () => { removeHighlight(id); hideBar(); }),
    ]);
  }

  function addHighlight(c) {
    if (!pending) return;
    const d = loadMemo();
    const h = { id: newId(), page, book: cur.book, ch: cur.ch, title: cur.title, ...pending, c, at: Date.now() };
    d.hl.push(h);
    saveMemo(d);
    getSelection().removeAllRanges();
    paint(h);
    hideBar();
  }

  function removeHighlight(id) {
    const d = loadMemo();
    d.hl = d.hl.filter((x) => x.id !== id);
    saveMemo(d);
    unwrap(id);
  }

  function updateNote(id, patch) {
    const d = loadMemo();
    const note = d.notes.find((x) => x.id === id);
    if (!note) return;
    Object.assign(note, patch);
    saveMemo(d);
  }

  function removeNote(id) {
    const d = loadMemo();
    d.notes = d.notes.filter((x) => x.id !== id);
    saveMemo(d);
  }

  // 消すボタンは押し間違いで書いた中身を失わないよう、2回押して消す形にする
  function buildConfirmButton(label, onConfirm) {
    const del = el('button', 'memo-del', label);
    del.type = 'button';
    let armed = 0;
    del.addEventListener('click', () => {
      if (armed) {
        clearTimeout(armed);
        armed = 0;
        del.textContent = label;
        onConfirm();
        return;
      }
      del.textContent = 'もう一度押すと消えます';
      armed = setTimeout(() => { armed = 0; del.textContent = label; }, 3000);
    });
    return del;
  }

  // ---- 付箋の手書き欄（Apple Pencil 用） ----
  function drawStroke(ctx, st, scale, from) {
    const p = st.p;
    ctx.strokeStyle = (INK_COLORS[st.c] || INK_COLORS.k)[1];
    ctx.fillStyle = ctx.strokeStyle;
    ctx.lineCap = 'round';
    if (p.length === 3 && from === 0) {
      ctx.beginPath();
      ctx.arc(p[0] * scale, p[1] * scale, (1 + p[2] / 50) * scale * 1.5, 0, Math.PI * 2);
      ctx.fill();
      return;
    }
    // 筆圧（0〜100）で線の太さを変え、鉛筆らしい強弱を出す
    for (let i = Math.max(from, 3); i < p.length; i += 3) {
      ctx.lineWidth = (2 + p[i + 2] / 20) * scale;
      ctx.beginPath();
      ctx.moveTo(p[i - 3] * scale, p[i - 2] * scale);
      ctx.lineTo(p[i] * scale, p[i + 1] * scale);
      ctx.stroke();
    }
  }

  function redrawInk(canvas, strokes) {
    const w = canvas.clientWidth;
    if (!w) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(w * INK_RATIO * dpr);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    strokes.forEach((st) => drawStroke(ctx, st, w / INK_W, 0));
  }

  // ペンとマウスでは書き、指は「指でも書く」を入れたときだけ書く。指でページを動かせるようにするため
  function bindDrawing(canvas, strokes, opts, onDone) {
    let cur = null;
    const point = (e) => {
      const r = canvas.getBoundingClientRect();
      const k = INK_W / r.width;
      const pressure = e.pointerType === 'pen' && e.pressure > 0 ? e.pressure : 0.5;
      return [Math.round((e.clientX - r.left) * k), Math.round((e.clientY - r.top) * k), Math.round(pressure * 100)];
    };
    canvas.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'touch' && !opts.finger) return;
      e.preventDefault();
      canvas.setPointerCapture(e.pointerId);
      cur = { c: opts.color, p: point(e) };
      strokes.push(cur);
      drawStroke(canvas.getContext('2d'), cur, canvas.clientWidth / INK_W, 0);
    });
    canvas.addEventListener('pointermove', (e) => {
      if (!cur) return;
      const from = cur.p.length;
      (e.getCoalescedEvents ? e.getCoalescedEvents() : [e]).forEach((ev) => cur.p.push(...point(ev)));
      drawStroke(canvas.getContext('2d'), cur, canvas.clientWidth / INK_W, from);
    });
    const end = () => {
      if (!cur) return;
      cur = null;
      onDone();
    };
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', end);
    // Safari では Pencil でもページが動いてしまうので、ペン（または指で書く設定）のときだけスクロールを止める
    const stopScroll = (e) => {
      if (opts.finger || [...e.touches].some((t) => t.touchType === 'stylus')) e.preventDefault();
    };
    canvas.addEventListener('touchstart', stopScroll, { passive: false });
    canvas.addEventListener('touchmove', stopScroll, { passive: false });
  }

  function inkToolButton(label, onTap) {
    const b = el('button', 'memo-tool', label);
    b.type = 'button';
    b.addEventListener('click', onTap);
    return b;
  }

  function buildInkTools(canvas, strokes, opts, save) {
    const tools = el('div', 'memo-ink-tools');
    const colorButtons = Object.entries(INK_COLORS).map(([c, [label, hex]]) => {
      const b = inkToolButton(label, () => {
        opts.color = c;
        colorButtons.forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      });
      // 暗い画面でも色がわかるよう、字の色ではなく地の色で見せる
      b.style.background = hex;
      b.style.color = '#fff';
      b.setAttribute('aria-pressed', String(c === opts.color));
      return b;
    });
    const finger = inkToolButton('指でも書く', () => {
      opts.finger = !opts.finger;
      finger.setAttribute('aria-pressed', String(opts.finger));
      canvas.style.touchAction = opts.finger ? 'none' : '';
    });
    finger.setAttribute('aria-pressed', 'false');
    const undo = inkToolButton('1つ戻す', () => {
      strokes.pop();
      redrawInk(canvas, strokes);
      save();
    });
    const clear = buildConfirmButton('全部消す', () => {
      strokes.length = 0;
      redrawInk(canvas, strokes);
      save();
    });
    tools.append(...colorButtons, finger, undo, clear);
    return tools;
  }

  // 幅の広い画面（iPad）では最初から手書き欄を出し、iPhone では押したときだけ出す
  function buildInk(note) {
    const strokes = (note.ink || []).map((st) => ({ c: st.c, p: st.p.slice() }));
    const area = el('div', 'memo-ink');
    const canvas = el('canvas');
    canvas.setAttribute('aria-label', '手書き欄');
    const opts = { color: 'k', finger: false };
    const save = () => updateNote(note.id, { ink: strokes.map((st) => ({ c: st.c, p: st.p.slice() })) });
    bindDrawing(canvas, strokes, opts, save);
    area.append(canvas, buildInkTools(canvas, strokes, opts, save));
    new ResizeObserver(() => redrawInk(canvas, strokes)).observe(canvas);
    const open = strokes.length > 0 || window.matchMedia('(min-width: 700px)').matches;
    area.hidden = !open;
    const toggle = inkToolButton('手書き欄', () => {
      area.hidden = !area.hidden;
      toggle.setAttribute('aria-pressed', String(!area.hidden));
    });
    toggle.setAttribute('aria-pressed', String(open));
    return { area, toggle };
  }

  function buildNote(note) {
    const box = el('div', 'memo-note bm-tool');
    if (note.quote) box.append(el('blockquote', '', note.quote));
    const ta = el('textarea');
    ta.value = note.body;
    ta.placeholder = 'ここに書きこむ';
    ta.setAttribute('aria-label', '付箋の書きこみ');
    let timer = 0;
    ta.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => updateNote(note.id, { body: ta.value }), 400);
    });
    ta.addEventListener('blur', () => updateNote(note.id, { body: ta.value }));
    const ink = buildInk(note);
    const row = el('div', 'memo-row');
    row.append(ink.toggle, buildConfirmButton('付箋を消す', () => { removeNote(note.id); box.remove(); }));
    box.append(ta, ink.area, row);
    return box;
  }

  // 付箋は段落のすぐ後ろに並べる。段落の中に入れると原文・訳の表示切替に巻きこまれるため
  function placeNote(note) {
    const unit = allUnits[note.n - 1];
    if (!unit) return null;
    let ref = unit;
    while (ref.nextElementSibling && ref.nextElementSibling.matches('.memo-note')) ref = ref.nextElementSibling;
    const box = buildNote(note);
    ref.after(box);
    return box;
  }

  function addNote(n, quote) {
    const d = loadMemo();
    const note = { id: newId(), page, book: cur.book, ch: cur.ch, title: cur.title, n, quote: quote.slice(0, 200), body: '', at: Date.now() };
    d.notes.push(note);
    saveMemo(d);
    const box = placeNote(note);
    if (box) box.querySelector('textarea').focus();
  }

  function buildNoteButton(n) {
    const btn = el('button', 'mark-button memo-add', '付箋');
    btn.type = 'button';
    btn.setAttribute('aria-label', 'この段落に付箋を貼る');
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      addNote(n, '');
    });
    return btn;
  }

  // iPhone・iPad ではボタンを押す瞬間に選択が外れるので、選択が消えただけでは帯を閉じず、ほかの所を押したら閉じる
  function onDocClick(e) {
    if (bar.contains(e.target)) return;
    if (!getSelection().isCollapsed) return;
    const mark = e.target.closest('mark.hl');
    if (mark) showMarkBar(mark.dataset.id);
    else if (!bar.hidden) hideBar();
  }

  function buildMemoItem(head, sub, href, onDelete, chip) {
    const li = el('li');
    const a = el('a');
    a.href = href;
    const top = el('span', '', head);
    if (chip) top.prepend(el('span', `memo-chip hl-${chip}`));
    a.append(top, el('small', '', sub));
    const del = el('button', 'bm-del', '外す');
    del.type = 'button';
    del.addEventListener('click', onDelete);
    li.append(a, del);
    return li;
  }

  function memoSection(heading, items, empty) {
    const box = el('div');
    const body = items.length ? el('ul') : el('p', 'bm-empty', empty);
    items.forEach((li) => body.append(li));
    box.append(el('h2', '', heading), body);
    return box;
  }

  function getMarks(book) {
    return live(loadStore().bm).filter((m) => m.book === book).map((m) => ({ ch: m.ch, p: m.p }))
      .sort((a, b) => a.ch - b.ch || a.p - b.p);
  }

  function setMarks(book, marks) {
    const others = live(loadStore().bm).filter((m) => m.book !== book);
    setCol('bm', [...others, ...marks.map((m) => markItem(book, m))]);
  }

  // 別の端末の分が届いたら描き直す。付箋を書いている最中は、書きかけを消さないよう付箋だけは触らない
  function refreshChapter() {
    if (!cur || !allUnits[0]?.isConnected) return;
    const marks = getMarks(cur.book).filter((m) => m.ch === cur.ch).map((m) => m.p);
    document.querySelectorAll('.para-no .mark-button:not(.memo-add)').forEach((b) => {
      const on = marks.includes(Number(b.dataset.p));
      b.setAttribute('aria-pressed', String(on));
      b.setAttribute('aria-label', on ? '栞を外す' : '栞をはさむ');
    });
    document.querySelectorAll('mark.hl').forEach((m) => unwrap(m.dataset.id));
    const d = loadMemo();
    d.hl.filter((h) => h.page === page).forEach(paint);
    if (document.querySelector('.memo-note:focus-within')) return;
    document.querySelectorAll('.memo-note').forEach((x) => x.remove());
    d.notes.filter((x) => x.page === page).forEach(placeNote);
  }

  async function syncNow() {
    await push();
    if (await pull()) {
      refreshChapter();
      refreshers.forEach((fn) => fn());
      options.onRemote?.();
    }
  }

  // 章を描き終えたら呼んでもらう。段落ごとに付箋ボタンを足し、その章のマーカーと付箋を描く
  function attachChapter(ctx) {
    cur = ctx;
    page = `${ctx.book}/${ctx.ch}`;
    allUnits = ctx.units;
    refreshers.length = 0;
    hideBar();
    allUnits.forEach((unit, i) => unit.querySelector('.para-no')?.append(buildNoteButton(i + 1)));
    const d = loadMemo();
    d.hl.filter((h) => h.page === page).forEach(paint);
    d.notes.filter((x) => x.page === page).forEach(placeNote);
  }

  // 目次に、その作品の付箋とマーカーの一覧を出す。押すとその段落へ飛ぶ
  function tocSection(book, hrefOf) {
    cur = null;
    refreshers.length = 0;
    const section = el('section', 'marks memo-list');
    const byPlace = (a, b) => a.ch - b.ch || a.n - b.n;
    const render = () => {
      const d = loadMemo();
      const drop = (key, id) => { d[key] = d[key].filter((x) => x.id !== id); saveMemo(d); render(); };
      const notes = d.notes.filter((m) => m.book === book).sort(byPlace).map((m) => buildMemoItem(`${m.title} ¶ ${m.n}`,
        m.body || (m.ink && m.ink.length ? '（手書き）' : m.quote) || '（まだ何も書いていません）', hrefOf(m.ch, m.n), () => drop('notes', m.id)));
      const hls = d.hl.filter((m) => m.book === book).sort(byPlace).map((m) => buildMemoItem(`${m.title} ¶ ${m.n}`,
        m.text, hrefOf(m.ch, m.n), () => drop('hl', m.id), m.c));
      section.replaceChildren(
        memoSection(`付箋（${notes.length}）`, notes, '段落番号の横の「付箋」を押すと、書きこめる付箋が貼れます。'),
        memoSection(`マーカー（${hls.length}）`, hls, '本文の文字を選ぶと、画面の上に色のボタンが出ます。'));
    };
    render();
    refreshers.push(render);
    return section;
  }

  function setupBar() {
    bar = el('div', 'memo-bar');
    bar.hidden = true;
    bar.setAttribute('role', 'toolbar');
    // パソコンでボタンを押したときに選んだ文字が外れないようにする
    bar.addEventListener('mousedown', (e) => e.preventDefault());
    document.body.append(bar);
    let timer = 0;
    document.addEventListener('selectionchange', () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const info = cur && readSelection();
        if (info) { pending = info; showSelectBar(); }
      }, 250);
    });
    document.addEventListener('click', onDocClick);
  }

  function init(opts) {
    options = opts;
    STORE_KEY = `${opts.key}:memo`;
    SYNC_KEY = `${opts.key}:memoSync`;
    setupBar();
    syncNow();
    // 別の端末で書いた物を拾えるよう、画面に戻ってきたら取り直す。離れるときは書きかけを送っておく
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') syncNow(); else push(true);
    });
  }

  return { init, getMarks, setMarks, attachChapter, tocSection };
})();
