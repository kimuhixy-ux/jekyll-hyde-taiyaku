#!/usr/bin/env python3
"""各作品の本文から、いまの日常会話でも使う英語フレーズを DeepSeek に選ばせ、data/phrases.json にまとめる。

使い方: python3 tools/extract_phrases.py [<id> ...] [--model ds-pro] [--jobs 4] [--round 2]
  id を省くと全作品。--append は data/phrases.json の並びを保ったまま、まだ入っていない作品の分を末尾に足す。--round 2 以降は、それまでに選んだ表現を避けて追加で選ばせる。済んだ作品は .deepseek-work/phrases/<id>.json に残り、やり直さない。
毎朝のメール（クラウドルーティン）は data/phrases.json を上から順に読む。
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / '.deepseek-work' / 'phrases'
RETRIES = 3
# DeepSeek が選んだが、古風・堅すぎる・当たり前すぎて日常会話の練習にならないと人の目で判断したもの
SKIP = {
  'make provision for', 'except at the hour when ~', 'could not have ... if ... had ordered it',
  'fall upon ...', 'care not a rap for', 'be fit to do', 'make a slave of someone',
  'keep the house together', 'within easy call', 'of no great consequence', 'I greatly fear (that) ...',
  'in a pitiable state', 'have an edge on someone', 'make merry', 'make bold to do', 'make shift',
  'linger out', 'a train of something', 'wriggle off ...', 'clear A of B', 'see the hang of (something)',
  'grow + 比較級', 'fall into position', 'perceptible to', 'button up one\'s coat',
  'cast in one\'s lot with someone', 'there is no statute of limitations', 'make an end of it',
  'take to (somewhere)', 'spell someone', 'hold someone to (someone/something)',
  'settle accounts with someone', 'make terms', 'cease to', 'nothing more', 'bring someone something',
  'get up', 'put up', 'pass by', 'look out', 'make someone ...', 'at length', 'take one\'s leave',
  'far from well', 'turn round', 'bring out', 'urge someone on', 'keep one\'s eyes closed',
  'give someone a turn', 'make a clean breast of something', 'shift for oneself', 'in quest of',
  'pass off', 'no sooner ... than', 'do someone a bad turn', 'draw back', 'draw to a close',
  'come out (after someone)', 'come near to', 'make one\'s way',
  'beg that you will do something', 'be lost in slumber', 'break in upon (someone\'s) thoughts',
  'judge that ...', 'possess oneself of something', 'smile on someone', 'in a single night',
  'for an instant', 'leave someone', 'make a pilgrimage to (somewhere)', 'pass over and over again',
  'nothing of ...', 'in the very act', 'in the drift of time', 'fly down', 'chance upon',
  'lay a spell on someone', 'sufficient unto oneself', 'bethink oneself', 'set one\'s face to someone',
  'warm someone good', 'whirl round and round', 'serve one\'s turn', 'one\'s very...', 'in want of',
  'in the affirmative', 'for worlds', 'wages of sin', 'live in some square or other', 'save that',
  'make good way', 'strike cold to (someone\'s) heart', 'chick nor child', 'toss to and fro',
  'agreeable to (someone)', 'go to thunder', 'in the eye of day', 'upon my word', 'lose by it',
  'ere long', 'in company with', 'come near to (doing something)', 'for ...\'s sake', 'lit up', 'go in',
  'tired of doing', 'in consequence', 'in a tone of ...', 'a sense of something', 'at variance with',
  'not at all astonished', 'give oneself up for lost', 'of what use is it ...?', 'fling oneself down',
}

PROMPT = """あなたは日本人に英会話を教える講師です。{author}『{title}』の英語本文から、
現代の日常会話でもそのまま使える定型表現・句動詞・言い回しを {count} 個選んでください。

選び方:
- 古語・文語・方言・その時代にしか通じない表現は選ばない。いま英語話者がふつうに口にするものだけ。
- 単語1語ではなく、2語以上のまとまり（例: make up one's mind / I'm afraid ... / Never mind.）。
- 作品の中でなるべく散らばるように選び、同じ表現を重ねない。

出力は JSON Lines（1行に1個のJSON、前置きや ``` は書かない）。キー:
  "phrase": 見出しの形（辞書形。one's / someone などで一般化してよい）
  "meaning": 日本語の意味（短く）
  "ref": 出てくる段落の番号（入力の [章-段落] の中身。例 "2-15"）
  "quote": その段落から、表現を含む1文を一字一句そのまま抜き出したもの
  "quoteJa": quote の自然な日本語訳
  "example": その表現を使った現代の日常会話の短い例文（英語）
  "exampleJa": 例文の日本語訳
  "note": 使う場面やニュアンスのひとこと（日本語、40字以内）

{avoid}本文:
"""


def load_book(book_id):
  paras = {}
  for f in sorted((ROOT / 'data' / book_id).glob('ch*.json')):
    ch = json.loads(f.read_text(encoding='utf-8'))
    for i, p in enumerate(ch['paragraphs'], 1):
      paras[f"{ch['no']}-{i}"] = p['en']
  return paras


def norm(s):
  # 引用符やダッシュの違いで照合に失敗しないよう、比べるときだけそろえる
  s = s.replace('_', '').replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
  return re.sub(r'\s+', ' ', s).strip()


def count_for(words):
  # 長い作品ほど多く選ぶ（短編5個〜長編12個）
  return max(5, min(12, words // 1500 + 4))


def ask(book, paras, model, avoid):
  words = sum(len(p.split()) for p in paras.values())
  note = f'次の表現はすでに選んであるので選ばない: {", ".join(sorted(avoid))}\n\n' if avoid else ''
  system = PROMPT.format(author=book['author'], title=book['titleJa'], count=count_for(words), avoid=note)
  text = '\n'.join(f'[{k}] {v}' for k, v in paras.items())
  res = subprocess.run(['llm', '-m', model, '--no-stream', '-s', system], input=text,
                       capture_output=True, text=True, timeout=1800)
  if res.returncode != 0 or not res.stdout.strip():
    raise RuntimeError(res.stderr.strip()[:300] or '返事が空')
  return res.stdout


def check(items, paras):
  """本文にない引用や番号違いは、取り違えた例文を送ることになるので捨てる"""
  ok, seen = [], set()
  for it in items:
    para = paras.get(str(it.get('ref', '')))
    keys = ('phrase', 'meaning', 'quote', 'quoteJa', 'example', 'exampleJa', 'note')
    if not para or not all(it.get(k) for k in keys) or norm(it['quote']) not in norm(para):
      continue
    if it['phrase'].lower() in seen:
      continue
    seen.add(it['phrase'].lower())
    ok.append({k: it[k] for k in ('phrase', 'meaning', 'ref') + keys[2:]})
  return ok


def extract(task):
  book, model, rnd, avoid = task
  dest = WORK / (f"{book['id']}.json" if rnd == 1 else f"{book['id']}-{rnd}.json")
  if dest.exists():
    return f"済 {book['id']}（前回分）"
  paras = load_book(book['id'])
  for attempt in range(1, RETRIES + 1):
    try:
      out = ask(book, paras, model, avoid)
    except Exception as e:  # 通信エラーもやり直す
      print(f"  {book['id']} {attempt}回目 失敗: {e}", file=sys.stderr)
      continue
    items = []
    for line in out.splitlines():
      line = line.strip()
      if line.startswith('{'):
        try:
          items.append(json.loads(line))
        except json.JSONDecodeError:
          pass
    good = check(items, paras)
    if len(good) >= 3:
      dest.write_text(json.dumps(good, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
      return f"済 {book['id']} {len(good)}/{len(items)}個"
    print(f"  {book['id']} {attempt}回目 使える表現が少ない ({len(good)}/{len(items)})", file=sys.stderr)
  return f"失敗 {book['id']}"


def phrase_key(phrase):
  # 「I'm afraid ...」と「I am afraid (that) ...」のような同じ表現を1つとみなす
  s = phrase.lower().replace('’', "'").replace("i am ", "i'm ")
  s = re.sub(r'\(.*?\)|\.\.\.|…|[~～]|\b(someone|something|somewhere)\b', ' ', s)
  return re.sub(r'\s+', ' ', s).strip()


def book_phrases(book_id):
  """1回目・2回目…に選んだ表現を順につなげる"""
  rounds = {}
  for path in WORK.glob(f'{book_id}*.json'):
    m = re.fullmatch(re.escape(book_id) + r'(?:-(\d+))?\.json', path.name)
    if m:
      rounds[int(m.group(1) or 1)] = json.loads(path.read_text(encoding='utf-8'))
  return [p for n in sorted(rounds) for p in rounds[n]]


def interleave(books, seen):
  """毎日いろいろな作品が混ざるよう、作品を順に1個ずつ取り出して並べる"""
  lists = []
  for b in books:
    lst = []
    for p in book_phrases(b['id']):
      key = phrase_key(p['phrase'])
      if key in seen or p['phrase'] in SKIP:
        continue
      seen.add(key)
      lst.append(dict(p, book=b['id'], titleJa=b['titleJa'], author=b['author']))
    lists.append(lst)
  out = []
  while any(lists):
    for lst in lists:
      if lst:
        out.append(lst.pop(0))
  return out


def write_phrases(out):
  (ROOT / 'data' / 'phrases.json').write_text(
    json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
  print(f'data/phrases.json に {len(out)} 個')


def merge(books):
  write_phrases(interleave(books, set()))


def append(books):
  """毎朝のメールは先頭から順に送るので、すでにある並びは変えずに新しい作品の分だけ末尾に足す"""
  path = ROOT / 'data' / 'phrases.json'
  old = json.loads(path.read_text(encoding='utf-8'))
  seen = {phrase_key(p['phrase']) for p in old}
  write_phrases(old + interleave([b for b in books if b['id'] not in {p['book'] for p in old}], seen))


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument('ids', nargs='*')
  ap.add_argument('--model', default='ds-pro')
  ap.add_argument('--jobs', type=int, default=4)
  ap.add_argument('--round', type=int, default=1)
  ap.add_argument('--append', action='store_true')
  args = ap.parse_args()
  books = json.loads((ROOT / 'data' / 'books.json').read_text(encoding='utf-8'))
  targets = [b for b in books if not args.ids or b['id'] in args.ids]
  WORK.mkdir(parents=True, exist_ok=True)
  with ThreadPoolExecutor(args.jobs) as ex:
    avoid = {p['phrase'] for b in books for p in book_phrases(b['id'])} if args.round > 1 else set()
    for msg in ex.map(extract, [(b, args.model, args.round, avoid) for b in targets]):
      print(msg, flush=True)
  if args.append:
    append(targets)
  else:
    merge(books)


if __name__ == '__main__':
  main()
