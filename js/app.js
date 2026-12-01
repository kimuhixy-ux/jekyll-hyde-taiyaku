'use strict';

const STORAGE_KEY = 'jekyllHydeTaiyaku';
const view = document.getElementById('view');
const backButton = document.getElementById('backButton');
const barTitle = document.getElementById('barTitle');
const modeButtons = document.querySelectorAll('.mode-switch button');

let toc = [];
let saveTimer = 0;

// 保存はブラウザ設定で使えないこともあるので、失敗しても動き続けるようにする
function loadState() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

function saveState(patch) {
  try {
    const next = { ...loadState(), ...patch };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // 保存できなくても読書そのものは続けられる
  }
}

// 原文の _x_ は斜体の印。innerHTML を使わず em 要素に組み立てる
function appendRichText(parent, text) {
  text.split(/_([^_]+)_/).forEach((part, i) => {
    if (!part) return;
    if (i % 2 === 1) {
      const em = document.createElement('em');
      em.textContent = part;
      parent.append(em);
    } else {
      parent.append(part);
    }
  });
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setMode(mode) {
  document.body.dataset.mode = mode;
  modeButtons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
  saveState({ mode });
}

function renderToc() {
  const state = loadState();
  const frag = document.getElementById('tocTemplate').content.cloneNode(true);
  const list = frag.querySelector('.chapter-list');
  toc.forEach((ch) => {
    const li = el('li');
    const btn = el('button');
    btn.type = 'button';
    btn.append(el('span', 'chapter-en', `${ch.no}. ${ch.titleEn}`));
    btn.append(el('span', 'chapter-ja', `${ch.titleJa}（${ch.paragraphs}段落・${ch.words.toLocaleString()}語）`));
    btn.addEventListener('click', () => { location.hash = `ch=${ch.no}`; });
    li.append(btn);
    list.append(li);
  });
  const resume = frag.querySelector('.resume-button');
  const last = toc.find((ch) => ch.no === state.chapter);
  if (last) {
    resume.hidden = false;
    resume.textContent = `続きから読む：第${last.no}章 ${last.titleJa}`;
    resume.addEventListener('click', () => { location.hash = `ch=${last.no}&p=${state.para || 1}`; });
  }
  view.replaceChildren(frag);
  backButton.hidden = true;
  barTitle.textContent = 'ジキルとハイド 対訳';
  window.scrollTo(0, 0);
}

function buildParagraph(p, index) {
  const box = el('article', 'para');
  box.id = `p${index + 1}`;
  box.append(el('div', 'para-no', `¶ ${index + 1}`));
  const en = el('p', 'para-en');
  en.lang = 'en';
  appendRichText(en, p.en);
  const ja = el('p', 'para-ja');
  appendRichText(ja, p.ja);
  box.append(en, ja);
  // 「訳を隠す」のときだけ、タップで訳の開閉を切り替える
  box.addEventListener('click', () => {
    if (document.body.dataset.mode === 'hide') box.classList.toggle('open');
  });
  return box;
}

function buildChapterNav(no) {
  const nav = el('nav', 'chapter-nav');
  const prev = toc.find((c) => c.no === no - 1);
  const next = toc.find((c) => c.no === no + 1);
  if (prev) {
    const b = el('button', '', `‹ 第${prev.no}章`);
    b.type = 'button';
    b.addEventListener('click', () => { location.hash = `ch=${prev.no}`; });
    nav.append(b);
  }
  const top = el('button', '', '目次');
  top.type = 'button';
  top.addEventListener('click', () => { location.hash = ''; });
  nav.append(top);
  if (next) {
    const b = el('button', '', `第${next.no}章 ›`);
    b.type = 'button';
    b.addEventListener('click', () => { location.hash = `ch=${next.no}`; });
    nav.append(b);
  }
  return nav;
}

async function renderChapter(no, paraNo) {
  view.replaceChildren(el('p', 'message', '読み込み中…'));
  const res = await fetch(`data/ch${String(no).padStart(2, '0')}.json`);
  if (!res.ok) throw new Error(`章データを読めませんでした (${res.status})`);
  const ch = await res.json();
  const head = el('header', 'chapter-head');
  head.append(el('h2', '', `${ch.no}. ${ch.titleEn}`), el('p', '', ch.titleJa));
  const frag = document.createDocumentFragment();
  frag.append(head);
  ch.paragraphs.forEach((p, i) => frag.append(buildParagraph(p, i)));
  frag.append(buildChapterNav(ch.no));
  view.replaceChildren(frag);
  backButton.hidden = false;
  barTitle.textContent = `第${ch.no}章 ${ch.titleJa}`;
  scrollToParagraph(paraNo);
  saveState({ chapter: ch.no, para: paraNo || 1 });
}

function scrollToParagraph(paraNo) {
  const target = paraNo > 1 ? document.getElementById(`p${paraNo}`) : null;
  if (!target) {
    window.scrollTo(0, 0);
    return;
  }
  const barHeight = document.querySelector('.top-bar').offsetHeight;
  window.scrollTo(0, target.getBoundingClientRect().top + window.scrollY - barHeight - 8);
}

// いま画面上端にある段落番号を覚えておき、次回そこから再開できるようにする
function rememberPosition() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const barHeight = document.querySelector('.top-bar').offsetHeight;
    const paras = view.querySelectorAll('.para');
    const current = [...paras].find((p) => p.getBoundingClientRect().bottom > barHeight + 8);
    if (current) saveState({ para: Number(current.id.slice(1)) });
  }, 300);
}

async function route() {
  const params = new URLSearchParams(location.hash.slice(1));
  const no = Number(params.get('ch'));
  try {
    if (toc.some((c) => c.no === no)) {
      await renderChapter(no, Number(params.get('p')) || 1);
    } else {
      renderToc();
    }
  } catch (err) {
    view.replaceChildren(el('p', 'message', `${err.message}。通信状態を確かめて、もう一度開いてください。`));
  }
}

// 固定バーの高さは端末幅で変わるため、本文の上余白を実測値に合わせる
function syncBarHeight() {
  const h = document.querySelector('.top-bar').offsetHeight;
  document.documentElement.style.setProperty('--bar-h', `${h}px`);
}

async function init() {
  setMode(loadState().mode || 'both');
  modeButtons.forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));
  backButton.addEventListener('click', () => { location.hash = ''; });
  syncBarHeight();
  window.addEventListener('resize', syncBarHeight);
  window.addEventListener('scroll', () => {
    if (!backButton.hidden) rememberPosition();
  }, { passive: true });
  try {
    const res = await fetch('data/toc.json');
    toc = await res.json();
  } catch {
    view.replaceChildren(el('p', 'message', '目次を読み込めませんでした。'));
    return;
  }
  window.addEventListener('hashchange', route);
  route();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js');
}

init();
