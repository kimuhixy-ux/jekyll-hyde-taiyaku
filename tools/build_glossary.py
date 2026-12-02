"""本文に出てくる語だけを EJDict（CC0）から抜き出して data/glossary.json を作る。

使い方: python3 tools/build_glossary.py <EJDict の src フォルダ> [ipa-dict の en_US.txt]
発音は ipa-dict（MIT, dohliam）から付ける。省略すると発音なしで作る。
全辞書（4.5万語）を端末に入れると重いので、収録作品で使う語に絞る。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORD_RE = re.compile(r"[A-Za-zÀ-ÿæœ]+(?:[’'-][A-Za-zÀ-ÿæœ]+)*")
# 「drinkの過去」のような変化形の項目から元の語を取り出す
BASE_RE = re.compile(r"^([A-Za-z][A-Za-z' -]*?)の(?:過去|複数|三人称|現在分詞|比較級|最上級|所有格)")


def load_dict(src):
  entries = {}
  for f in sorted(Path(src).glob('*.txt')):
    for line in f.read_text(encoding='utf-8').splitlines():
      if '\t' not in line:
        continue
      heads, meaning = line.split('\t', 1)
      meaning = meaning.replace('『', '').replace('』', '')
      for h in heads.split(','):
        entries.setdefault(h.strip().lower(), meaning)
  return entries


def candidates(word):
  """規則変化を外した元の形の候補。辞書に変化形がない語のために使う"""
  w = word.replace('’', "'")
  out = [w]
  if w.endswith("'s"):
    w = w[:-2]
    out.append(w)
  rules = [('ies', 'y'), ('ied', 'y'), ('ier', 'y'), ('iest', 'y'), ('ily', 'y'), ('es', ''), ('s', ''),
           ('ed', ''), ('ed', 'e'), ('d', ''), ('ing', ''), ('ing', 'e'), ('er', ''), ('er', 'e'),
           ('est', ''), ('est', 'e'), ('ly', ''), ('ly', 'le'), ('ness', ''), ('ment', '')]
  for suf, rep in rules:
    if w.endswith(suf) and len(w) - len(suf) >= 2:
      stem = w[: len(w) - len(suf)] + rep
      out.append(stem)
      # stopped → stop のように子音を重ねた形
      if rep == '' and len(stem) >= 3 and stem[-1] == stem[-2]:
        out.append(stem[:-1])
  return out


def lookup(word, entries):
  result = []
  for c in candidates(word):
    if c in entries and c not in [r['head'] for r in result]:
      result.append({'head': c, 'meaning': entries[c]})
      base = BASE_RE.match(entries[c])
      if base and base.group(1).lower() in entries:
        b = base.group(1).lower()
        result.append({'head': b, 'meaning': entries[b]})
      break
  return result


def load_pron(path):
  """ipa-dict の米音を読む。辞書ふうに見慣れた r・l に置き換える（ɹ・ɫ は細かすぎて学習者には読みにくい）"""
  prons = {}
  for line in Path(path).read_text(encoding='utf-8').splitlines():
    word, ipa = line.split('\t', 1)
    # 複数の読みがある語は最初の読みだけを出す
    first = ipa.split(',')[0].strip().strip('/')
    prons[word.lower()] = '/' + first.replace('ɹ', 'r').replace('ɫ', 'l') + '/'
  return prons


def guess_pron(word, prons):
  """ipa-dict に見出しがない語は、元の形・複合語の部品から発音を組み立てる"""
  if word in prons:
    return prons[word]
  if word.endswith("'s") and word[:-2] in prons:
    base = prons[word[:-2]].strip('/')
    # 所有格の 's は直前の音で /əz/・/s/・/z/ に変わる
    tail = 'əz' if base[-1] in 'szʃʒ' or base.endswith(('tʃ', 'dʒ')) else 's' if base[-1] in 'ptkfθ' else 'z'
    return '/' + base + tail + '/'
  if '-' in word:
    parts = [guess_pron(p, prons) for p in word.split('-') if p]
    if parts and all(parts):
      return '/' + '-'.join(p.strip('/') for p in parts) + '/'
  return None


def load_pron_extra():
  """人名や古い綴りなど組み立てられない語の発音は source/glossary_pron.tsv で補う"""
  path = ROOT / 'source' / 'glossary_pron.tsv'
  if not path.exists():
    return {}
  return dict(line.split('\t', 1) for line in path.read_text(encoding='utf-8').splitlines() if '\t' in line)


def add_pron(glossary, prons):
  extra = load_pron_extra()
  for word, hits in glossary.items():
    for hit in hits:
      # races のように見出しが別の語に当たっても、本文の語そのものの発音を先に使う
      pron = extra.get(word) or guess_pron(word, prons) if hit is hits[0] else None
      pron = pron or prons.get(hit['head'])
      if pron:
        hit['pron'] = pron


def load_extra():
  """辞書にない人名・複合語は source/glossary_extra.tsv で補う（辞書より優先する）"""
  extra = {}
  for line in (ROOT / 'source' / 'glossary_extra.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
      word, meaning = line.split('\t', 1)
      extra[word] = meaning
  return extra


def main():
  entries = load_dict(sys.argv[1])
  words = set()
  for f in sorted((ROOT / 'data').glob('*/ch*.json')):
    for p in json.loads(f.read_text(encoding='utf-8'))['paragraphs']:
      words.update(w.lower().replace('’', "'") for w in WORD_RE.findall(p['en'].replace('_', '')))
  extra = load_extra()
  glossary, missing = {}, []
  for w in sorted(words):
    hit = [{'head': w, 'meaning': extra[w]}] if w in extra else lookup(w, entries)
    # Bartleby's や Otises のような所有格・複数形は、補った元の形の意味を出す
    base = next((c for c in candidates(w) if c in extra), None)
    if not hit and base:
      hit = [{'head': base, 'meaning': extra[base]}]
    if hit:
      glossary[w] = hit
    else:
      missing.append(w)
  if len(sys.argv) > 2:
    add_pron(glossary, load_pron(sys.argv[2]))
  (ROOT / 'data' / 'glossary.json').write_text(
    json.dumps(glossary, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
  print(f'{len(words)}語中 {len(glossary)}語を収録、見つからない語 {len(missing)}')
  print(f'発音なし {sum(1 for hits in glossary.values() if "pron" not in hits[0])}語')
  print(' '.join(missing))


if __name__ == '__main__':
  main()
