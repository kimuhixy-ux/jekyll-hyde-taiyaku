"""Gutenberg の英文と source/ja/chNN.txt の訳を段落番号で突き合わせ、data/*.json を作る。

使い方:
  python3 tools/build_data.py dump      # 英文を章ごとに番号つきで source/en/ に書き出す
  python3 tools/build_data.py build     # 訳と組み合わせて data/ を作る（段落数が合わなければ止まる）
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'source' / 'pg43.txt'

# 目次と同じ順。本文中の見出し行をこの文字列で探す
CHAPTERS = [
    ('STORY OF THE DOOR', '戸口の話'),
    ('SEARCH FOR MR. HYDE', 'ハイド氏を探して'),
    ('DR. JEKYLL WAS QUITE AT EASE', 'ジキル博士はすっかりくつろいでいた'),
    ('THE CAREW MURDER CASE', 'カルー殺人事件'),
    ('INCIDENT OF THE LETTER', '手紙の一件'),
    ('INCIDENT OF DR. LANYON', 'ラニョン博士の一件'),
    ('INCIDENT AT THE WINDOW', '窓辺の出来事'),
    ('THE LAST NIGHT', '最後の夜'),
    ('DR. LANYON’S NARRATIVE', 'ラニョン博士の手記'),
    ('HENRY JEKYLL’S FULL STATEMENT OF THE CASE', 'ヘンリー・ジキルによる事件の全容の陳述'),
]


def read_chapters():
    lines = SRC.read_text(encoding='utf-8').split('\n')
    end = next(i for i, l in enumerate(lines) if l.startswith('*** END OF'))
    # 目次の見出しは先頭が空白なので、行頭から始まる見出しだけを本文の章とみなす
    starts = [next(i for i, l in enumerate(lines) if l == title) for title, _ in CHAPTERS]
    chapters = []
    for n, start in enumerate(starts):
        stop = starts[n + 1] if n + 1 < len(starts) else end
        body = '\n'.join(lines[start + 1:stop])
        paras = [re.sub(r'\s*\n\s*', ' ', p).strip() for p in re.split(r'\n\s*\n', body)]
        chapters.append([p for p in paras if p])
    return chapters


def dump(chapters):
    out = ROOT / 'source' / 'en'
    out.mkdir(exist_ok=True)
    for n, paras in enumerate(chapters, 1):
        text = '\n'.join(f'[{i}] {p}' for i, p in enumerate(paras, 1))
        (out / f'ch{n:02d}.txt').write_text(text + '\n', encoding='utf-8')
        print(f'ch{n:02d}: {len(paras)} paragraphs, {sum(len(p.split()) for p in paras)} words')


def read_ja(n):
    path = ROOT / 'source' / 'ja' / f'ch{n:02d}.txt'
    ja = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\[(\d+)\]\s*(.+)', line)
        if m:
            ja[int(m.group(1))] = m.group(2).strip()
    return ja


def build(chapters):
    toc = []
    for n, paras in enumerate(chapters, 1):
        ja = read_ja(n)
        missing = [i for i in range(1, len(paras) + 1) if i not in ja]
        extra = [i for i in ja if i > len(paras)]
        if missing or extra:
            sys.exit(f'ch{n:02d}: 訳が足りない段落 {missing} / 余分な段落 {extra}')
        en_title, ja_title = CHAPTERS[n - 1]
        data = {
            'no': n,
            'titleEn': en_title,
            'titleJa': ja_title,
            'paragraphs': [{'en': p, 'ja': ja[i]} for i, p in enumerate(paras, 1)],
        }
        (ROOT / 'data' / f'ch{n:02d}.json').write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        toc.append({'no': n, 'titleEn': en_title, 'titleJa': ja_title, 'paragraphs': len(paras),
                    'words': sum(len(p.split()) for p in paras)})
    (ROOT / 'data' / 'toc.json').write_text(
        json.dumps(toc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('ok', [t['paragraphs'] for t in toc])


if __name__ == '__main__':
    chs = read_chapters()
    {'dump': dump, 'build': build}[sys.argv[1]](chs)
