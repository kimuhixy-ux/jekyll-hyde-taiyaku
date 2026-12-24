'use strict';

// 保存場所の名前は1冊だけだった頃のまま。変えると読書位置や選んだ単語が消えてしまう
const STORAGE_KEY = 'jekyllHydeTaiyaku';
const APP_TITLE = '英米古典 対訳';
const view = document.getElementById('view');
const backButton = document.getElementById('backButton');
const barTitle = document.getElementById('barTitle');
const modeButtons = document.querySelectorAll('.mode-switch button');
const verticalButton = document.getElementById('verticalButton');

let books = [];
let currentBook = null;
let toc = [];
const tocCache = new Map();
let backHash = '';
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

// 読書位置は作品ごとに覚える。最後に開いた作品も覚えて、本棚から続きへ飛べるようにする
function saveBookState(patch) {
  const state = loadState();
  const bookStates = { ...state.books };
  bookStates[currentBook.id] = { ...bookStates[currentBook.id], ...patch };
  saveState({ books: bookStates, lastBook: currentBook.id });
}

// 1冊だけだった頃の読書位置を、ジキルとハイドの位置として引き継ぐ
function migrateState() {
  const state = loadState();
  if (!state.chapter || state.books) return;
  saveState({
    books: { 'jekyll-hyde': { chapter: state.chapter, para: state.para || 1 } },
    lastBook: 'jekyll-hyde',
    chapter: undefined,
    para: undefined,
  });
}

function chapterHash(no, paraNo) {
  return `book=${currentBook.id}&ch=${no}${paraNo > 1 ? `&p=${paraNo}` : ''}`;
}

function unitLabel(no) {
  return `第${no}${currentBook.unit}`;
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
  keepPosition(() => { document.body.dataset.mode = mode; });
  modeButtons.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
  verticalButton.hidden = mode !== 'ja';
  saveState({ mode });
}

// 縦書きは「訳だけ」のときだけ効く（条件は CSS 側）。押すたびに縦と横を切り替える
function setVertical(on) {
  keepPosition(() => { document.body.dataset.vertical = on ? 'on' : 'off'; });
  verticalButton.setAttribute('aria-pressed', String(on));
  saveState({ vertical: on });
}

// 組み方が変わると段落の位置が大きくずれるので、切り替える前に読んでいた段落へ戻す
function keepPosition(change) {
  const paraNo = currentParagraph();
  change();
  if (paraNo) scrollToParagraph(paraNo);
}

// 縦書きかどうかは条件を JS で二重に持たず、実際に組まれた向きで決める
function isVertical() {
  return getComputedStyle(view).writingMode === 'vertical-rl';
}

function listButton(titleEn, titleJa, onClick) {
  const li = el('li');
  const btn = el('button');
  btn.type = 'button';
  btn.append(el('span', 'chapter-en', titleEn), el('span', 'chapter-ja', titleJa));
  btn.addEventListener('click', onClick);
  li.append(btn);
  return li;
}

function renderShelf() {
  const state = loadState();
  const frag = document.getElementById('shelfTemplate').content.cloneNode(true);
  const list = frag.querySelector('.chapter-list');
  books.forEach((book) => {
    const label = `${book.authorShort}『${book.titleJa}』（${book.year}年）`;
    list.append(listButton(book.titleEn, label, () => { location.hash = `book=${book.id}`; }));
  });
  const last = books.find((b) => b.id === state.lastBook);
  const pos = last && state.books?.[last.id];
  if (pos?.chapter) {
    const resume = frag.querySelector('.resume-button');
    resume.hidden = false;
    resume.textContent = `続きから読む：『${last.titleJa}』第${pos.chapter}${last.unit}`;
    resume.addEventListener('click', () => {
      location.hash = `book=${last.id}&ch=${pos.chapter}&p=${pos.para || 1}`;
    });
  }
  currentBook = null;
  view.replaceChildren(frag);
  backButton.hidden = true;
  barTitle.textContent = APP_TITLE;
  window.scrollTo(0, 0);
}

function fillBookInfo(frag) {
  frag.querySelector('.book-title').textContent = currentBook.titleEn;
  const sub = frag.querySelector('.book-sub');
  sub.append(`${currentBook.author}（${currentBook.year}年）`, el('br'), currentBook.subtitleJa);
  frag.querySelector('.credit-source').textContent =
    `英文：Project Gutenberg 電子テキスト #${currentBook.gutenberg}（パブリックドメイン）。`;
}

function renderToc() {
  const pos = loadState().books?.[currentBook.id] || {};
  const frag = document.getElementById('tocTemplate').content.cloneNode(true);
  fillBookInfo(frag);
  const list = frag.querySelector('.chapter-list');
  toc.forEach((ch) => {
    const label = `${ch.titleJa}（${ch.paragraphs}段落・${ch.words.toLocaleString()}語）`;
    list.append(listButton(`${ch.no}. ${ch.titleEn}`, label, () => { location.hash = chapterHash(ch.no); }));
  });
  const resume = frag.querySelector('.resume-button');
  const last = toc.find((ch) => ch.no === pos.chapter);
  if (last) {
    resume.hidden = false;
    resume.textContent = `続きから読む：${unitLabel(last.no)} ${last.titleJa}`;
    resume.addEventListener('click', () => { location.hash = chapterHash(last.no, pos.para || 1); });
  }
  const marks = loadMarks();
  const memoList = taiyakuMemo.tocSection(currentBook.id, (ch, p) => `#${chapterHash(ch, p)}`);
  resume.after(...(marks.length ? [buildMarkList(marks)] : []), memoList);
  view.replaceChildren(frag);
  setBack('‹ 本棚', '');
  barTitle.textContent = currentBook.titleJa;
  window.scrollTo(0, 0);
}

function setBack(label, hash) {
  backButton.hidden = false;
  backButton.textContent = label;
  backHash = hash;
}

// ---- 栞 ----
// 自動で動く読書位置とは別に、あとで戻りたい段落を自分で残せるよう、作品ごとに章と段落の組で持つ
function loadMarks() {
  return taiyakuMemo.getMarks(currentBook.id);
}

function isMarked(marks, chNo, paraNo) {
  return marks.some((m) => m.ch === chNo && m.p === paraNo);
}

function toggleMark(chNo, paraNo) {
  const marks = loadMarks();
  const on = !isMarked(marks, chNo, paraNo);
  const next = on
    ? [...marks, { ch: chNo, p: paraNo }].sort((a, b) => a.ch - b.ch || a.p - b.p)
    : marks.filter((m) => !(m.ch === chNo && m.p === paraNo));
  taiyakuMemo.setMarks(currentBook.id, next);
  return on;
}

function buildMarkButton(chNo, paraNo, marks) {
  const btn = el('button', 'mark-button', '栞');
  btn.type = 'button';
  btn.dataset.p = paraNo;
  const show = (on) => {
    btn.setAttribute('aria-pressed', String(on));
    btn.setAttribute('aria-label', on ? '栞を外す' : '栞をはさむ');
  };
  show(isMarked(marks, chNo, paraNo));
  btn.addEventListener('click', (e) => {
    // 「訳を隠す」のときの段落タップ（訳の開閉）まで一緒に起きないようにする
    e.stopPropagation();
    show(toggleMark(chNo, paraNo));
  });
  return btn;
}

function buildMarkList(marks) {
  const section = el('section', 'marks');
  const list = el('ol', 'chapter-list');
  marks.forEach((m) => {
    const ch = toc.find((c) => c.no === m.ch);
    if (!ch) return;
    list.append(listButton(`${unitLabel(m.ch)} ¶ ${m.p}`, ch.titleJa, () => { location.hash = chapterHash(m.ch, m.p); }));
  });
  section.append(el('h2', 'marks-title', `栞（${marks.length}）`), list);
  return section;
}

function buildParagraph(p, index, chNo, marks) {
  const box = el('article', 'para');
  box.id = `p${index + 1}`;
  const no = el('div', 'para-no');
  no.append(el('span', '', `¶ ${index + 1}`), buildMarkButton(chNo, index + 1, marks));
  box.append(no);
  const en = el('p', 'para-en');
  en.lang = 'en';
  appendRichText(en, p.en);
  en.addEventListener('contextmenu', (e) => handleWordMenu(e, en, p, { chNo, paraNo: index + 1 }));
  paraInfo.set(en, { p, where: { chNo, paraNo: index + 1 } });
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
    const b = el('button', '', `‹ ${unitLabel(prev.no)}`);
    b.type = 'button';
    b.addEventListener('click', () => { location.hash = chapterHash(prev.no); });
    nav.append(b);
  }
  const top = el('button', '', '目次');
  top.type = 'button';
  top.addEventListener('click', () => { location.hash = `book=${currentBook.id}`; });
  nav.append(top);
  if (next) {
    const b = el('button', '', `${unitLabel(next.no)} ›`);
    b.type = 'button';
    b.addEventListener('click', () => { location.hash = chapterHash(next.no); });
    nav.append(b);
  }
  return nav;
}

async function renderChapter(no, paraNo) {
  view.replaceChildren(el('p', 'message', '読み込み中…'));
  const res = await fetch(`data/${currentBook.id}/ch${String(no).padStart(2, '0')}.json`);
  if (!res.ok) throw new Error(`章データを読めませんでした (${res.status})`);
  const ch = await res.json();
  const head = el('header', 'chapter-head');
  head.append(el('h2', '', `${ch.no}. ${ch.titleEn}`), el('p', '', ch.titleJa));
  const frag = document.createDocumentFragment();
  frag.append(head);
  const marks = loadMarks();
  ch.paragraphs.forEach((p, i) => frag.append(buildParagraph(p, i, ch.no, marks)));
  frag.append(buildChapterNav(ch.no));
  view.replaceChildren(frag);
  taiyakuMemo.attachChapter({ book: currentBook.id, ch: ch.no, title: unitLabel(ch.no), units: [...view.querySelectorAll('.para')] });
  setBack('‹ 目次', `book=${currentBook.id}`);
  barTitle.textContent = `${unitLabel(ch.no)} ${ch.titleJa}`;
  scrollToParagraph(paraNo);
  saveBookState({ chapter: ch.no, para: paraNo || 1 });
}

function scrollToParagraph(paraNo) {
  const target = paraNo > 1 ? document.getElementById(`p${paraNo}`) : null;
  if (isVertical()) {
    scrollVertical(target);
    return;
  }
  if (!target) {
    window.scrollTo(0, 0);
    return;
  }
  const barHeight = document.querySelector('.top-bar').offsetHeight;
  window.scrollTo(0, target.getBoundingClientRect().top + window.scrollY - barHeight - 8);
}

// 縦書きでは本文の欄が右から左へ流れるので、窓ではなく本文の欄を横に動かし、段落の右端を画面の右に合わせる
function scrollVertical(target) {
  window.scrollTo(0, 0);
  if (!target) {
    view.scrollLeft = 0;
    return;
  }
  view.scrollLeft += target.getBoundingClientRect().right - view.getBoundingClientRect().right + 16;
}

// いま読んでいる段落の番号。縦書きでは画面の右端、横書きでは上のバーの下端を基準にする
function currentParagraph() {
  const paras = [...view.querySelectorAll('.para')];
  if (isVertical()) {
    const right = view.getBoundingClientRect().right - 24;
    const current = paras.find((p) => p.getBoundingClientRect().left < right);
    return current ? Number(current.id.slice(1)) : 0;
  }
  const barHeight = document.querySelector('.top-bar').offsetHeight;
  const current = paras.find((p) => p.getBoundingClientRect().bottom > barHeight + 8);
  return current ? Number(current.id.slice(1)) : 0;
}

// いま画面上端にある段落番号を覚えておき、次回そこから再開できるようにする
function rememberPosition() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const paraNo = currentParagraph();
    if (paraNo && currentBook) saveBookState({ para: paraNo });
  }, 300);
}

// ---- 覚えたい単語を選んで単語帳アプリへ送る ----

const PICKED_KEY = 'jekyllHydeTaiyaku:pickedWords';
// 単語帳アプリが文型クイズ用に読む形式に合わせる（見出し行＋JSON）
const WORDS_HEADER = 'BUNKEI-QUIZ-WORDS';

function loadPickedWords() {
  try {
    return JSON.parse(localStorage.getItem(PICKED_KEY)) || [];
  } catch {
    return [];
  }
}

function savePickedWords(words) {
  try {
    localStorage.setItem(PICKED_KEY, JSON.stringify(words));
  } catch {
    // 保存できない環境では、送るまでのあいだ画面上の選択だけが頼りになる
  }
  updateSendBar();
}

// 段落が長いと例文として読みにくいので、その語を含む1文だけを切り出す
function findSentence(text, word) {
  const sentences = text.split(/(?<=[.!?;:—])\s+(?=[“"‘A-Z])/);
  const pattern = new RegExp(`(^|[^A-Za-z])${word.replace(/[’'-]/g, '.')}([^A-Za-z]|$)`, 'i');
  return { sentence: sentences.find((s) => pattern.test(s)) || text, isWhole: sentences.length === 1 };
}

// 文頭の大文字は辞書の見出しに合わせて小文字にする。人名・地名は作品ごとの一覧に従って大文字のまま残す
function normalizeWord(word) {
  const isProperNoun = (currentBook?.properNouns || []).some((name) => word.startsWith(name));
  return /^[A-Z][a-z’'-]*$/.test(word) && !isProperNoun ? word.toLowerCase() : word;
}

function addPickedWord(word, p, where, meaning, bases) {
  const words = loadPickedWords();
  if (words.some((w) => w.word.toLowerCase() === word.toLowerCase())) return false;
  const plainEn = p.en.replace(/_/g, '');
  const { sentence, isWhole } = findSentence(plainEn, word);
  words.push({
    word,
    meaning,
    // 単語帳が drank と drink のような変化形を同じ語として扱えるよう、辞書の元の形も渡す
    bases,
    sentence,
    // 訳は段落単位なので、段落が1文のときだけ添える（1文に長い段落訳が付くと対応がずれる）
    translation: isWhole ? p.ja.replace(/_/g, '') : '',
    source: `${currentBook.authorShort}『${currentBook.titleJa}』${unitLabel(where.chNo)} ¶${where.paraNo}`,
  });
  savePickedWords(words);
  return true;
}

// ダブルクリックで選んだ語を右クリックで送る。選択がないときは普段の右クリックメニューを出す
function handleWordMenu(e, en, p, where) {
  const selection = window.getSelection();
  if (!selection || !en.contains(selection.anchorNode)) return;
  const match = selection.toString().match(/[A-Za-zÀ-ÿæœ]+(?:[’'-][A-Za-zÀ-ÿæœ]+)*/);
  if (!match) return;
  e.preventDefault();
  showWordPanel(normalizeWord(match[0]), p, where);
}

let glossary = null;
let panelTarget = null;
// 長押しで選ばれた語から、その段落のデータを引くため
const paraInfo = new WeakMap();
let selectionTimer = 0;

// iPhone には右クリックがないので、長押しで語を選んで指を止めたら意味を出す。
// 選択のつまみを動かしている途中で出ないよう、選択が少し止まるのを待つ
function watchTouchSelection() {
  document.addEventListener('selectionchange', () => {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(showPanelForSelection, 500);
  });
}

function showPanelForSelection() {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed) return;
  const node = selection.anchorNode;
  const en = (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement)?.closest('.para-en');
  const info = en && paraInfo.get(en);
  const match = selection.toString().match(/[A-Za-zÀ-ÿæœ]+(?:[’'-][A-Za-zÀ-ÿæœ]+)*/);
  if (!info || !match) return;
  showWordPanel(normalizeWord(match[0]), info.p, info.where);
}

// 辞書は1MBを超えるので、最初に右クリックしたときに初めて読む
async function loadGlossary() {
  if (glossary) return glossary;
  try {
    glossary = await (await fetch('data/glossary.json')).json();
  } catch {
    return {};
  }
  return glossary;
}

// 変化形は元の語の意味も並べる（drank なら drink の意味も出す）
async function showWordPanel(word, p, where) {
  const entries = (await loadGlossary())[word.toLowerCase().replace(/’/g, "'")] || [];
  const box = document.getElementById('panelMeaning');
  box.replaceChildren();
  entries.forEach((entry) => {
    const line = el('p', '', '');
    line.append(el('span', 'panel-head', entry.head));
    // 人名など発音データにない語もあるので、あるときだけ出す
    if (entry.pron) line.append(' ', el('span', 'panel-pron', entry.pron));
    line.append(`　${entry.meaning}`);
    box.append(line);
  });
  if (entries.length === 0) box.append(el('p', '', '辞書に見つかりませんでした。意味は単語帳で書き足せます。'));
  const meaning = entries.map((entry) => `${entry.head}：${entry.meaning}`).join(' ／ ');
  panelTarget = { word, p, where, meaning, bases: entries.map((entry) => entry.head) };
  document.getElementById('panelWord').textContent = word;
  document.getElementById('wordPanel').hidden = false;
}

function sendPanelWord() {
  const { word, p, where, meaning, bases } = panelTarget;
  const added = addPickedWord(word, p, where, meaning, bases);
  document.getElementById('wordPanel').hidden = true;
  // 選んだままだと次の語を選ぶときに邪魔なので、送ったら選択を外す
  window.getSelection()?.removeAllRanges();
  // クリップボードは上書きされるので、毎回それまでに選んだ語をまとめてコピーする
  handleSendWords(added ? `「${word}」を追加。` : `「${word}」は追加済み。`);
}

function updateSendBar() {
  const count = loadPickedWords().length;
  const bar = document.getElementById('sendBar');
  bar.hidden = count === 0;
  document.body.classList.toggle('has-send-bar', count > 0);
  document.getElementById('sendButton').textContent = `単語帳へ送る（${count}語）`;
}

// 単語帳は別のサイトで保存場所も別なので、クリップボード経由で受け渡す
async function handleSendWords(prefix = '') {
  const words = loadPickedWords();
  const payload = `${WORDS_HEADER}\n${JSON.stringify(words)}`;
  const message = document.getElementById('sendMessage');
  const box = document.getElementById('sendText');
  try {
    await navigator.clipboard.writeText(payload);
    box.hidden = true;
    message.textContent = '';
    // コピーできたら下のバーは用済みなので隠し、本文を広く使えるようにする
    document.getElementById('sendBar').hidden = true;
    document.body.classList.remove('has-send-bar');
  } catch {
    // 自動コピーを断られた環境でも渡せるよう、文字列を見せて手でコピーしてもらう
    box.value = payload;
    box.hidden = false;
    box.select();
    message.textContent = `${prefix}自動でコピーできませんでした。下の欄を長押しして「すべてを選択」→「コピー」してください。`;
  }
}

function clearPickedWords() {
  document.getElementById('sendMessage').textContent = '';
  document.getElementById('sendText').hidden = true;
  savePickedWords([]);
}

// 目次は作品ごとに初めて開いたときだけ読む
async function openBook(book) {
  if (!tocCache.has(book.id)) {
    const res = await fetch(`data/${book.id}/toc.json`);
    if (!res.ok) throw new Error(`目次を読めませんでした (${res.status})`);
    tocCache.set(book.id, await res.json());
  }
  currentBook = book;
  toc = tocCache.get(book.id);
}

async function route() {
  const params = new URLSearchParams(location.hash.slice(1));
  // 本棚ができる前の「ch=3」だけのリンクは、ジキルとハイドとして開く
  const bookId = params.get('book') || (params.has('ch') ? 'jekyll-hyde' : '');
  const book = books.find((b) => b.id === bookId);
  const no = Number(params.get('ch'));
  try {
    if (!book) {
      renderShelf();
      return;
    }
    await openBook(book);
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
  migrateState();
  setMode(loadState().mode || 'both');
  modeButtons.forEach((b) => b.addEventListener('click', () => setMode(b.dataset.mode)));
  setVertical(Boolean(loadState().vertical));
  verticalButton.addEventListener('click', () => setVertical(verticalButton.getAttribute('aria-pressed') !== 'true'));
  backButton.addEventListener('click', () => { location.hash = backHash; });
  document.getElementById('sendButton').addEventListener('click', () => handleSendWords());
  document.getElementById('clearButton').addEventListener('click', clearPickedWords);
  document.getElementById('panelSend').addEventListener('click', sendPanelWord);
  // マウスで操作する PC は右クリックで出すので、指で操作する端末だけ長押しで出す
  if (window.matchMedia('(hover: none)').matches) watchTouchSelection();
  document.getElementById('panelClose').addEventListener('click', () => {
    document.getElementById('wordPanel').hidden = true;
  });
  updateSendBar();
  syncBarHeight();
  window.addEventListener('resize', syncBarHeight);
  const onScroll = () => {
    if (view.querySelector('.para')) rememberPosition();
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  // 縦書きのときは本文の欄そのものが横に動く
  view.addEventListener('scroll', onScroll, { passive: true });
  // PC のホイールは縦にしか回らないので、縦書きのときは横送りに読み替える
  view.addEventListener('wheel', (e) => {
    if (!isVertical() || e.target.closest('.memo-note') || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    e.preventDefault();
    view.scrollLeft -= e.deltaY;
  }, { passive: false });
  try {
    const res = await fetch('data/books.json');
    books = await res.json();
  } catch {
    view.replaceChildren(el('p', 'message', '本棚を読み込めませんでした。'));
    return;
  }
  taiyakuMemo.init({
    key: STORAGE_KEY,
    // 栞は前の版では読書位置と同じ所に入れていたので、最初の1回だけ付箋と同じ保存場所へ移す
    legacyMarks: () => Object.fromEntries(Object.entries(loadState().books || {}).map(([id, b]) => [id, b.marks || []])),
    // 目次を開いているときに別の端末の栞が届いたら、一覧を出し直す
    onRemote: () => { if (currentBook && view.querySelector('.credit-source')) renderToc(); },
  });
  window.addEventListener('hashchange', route);
  route();
  if ('serviceWorker' in navigator) {
    // 更新で sw が入れ替わったら1回だけ読み直す（そうしないと開いている画面が古いまま残る）
    const hadController = Boolean(navigator.serviceWorker.controller);
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (hadController) location.reload();
    });
    navigator.serviceWorker.register('sw.js');
  }
}

init();
