"""Gutenberg の英文と訳ファイルを段落番号で突き合わせ、data/<作品>/*.json を作る。

使い方:
  python3 tools/build_data.py dump <作品>    # 英文を章ごとに番号つきで書き出す（訳を書くときの台本）
  python3 tools/build_data.py build <作品>   # 訳と組み合わせて data/<作品>/ を作る（段落数が合わなければ止まる）
  python3 tools/build_data.py build all
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 章の区切りは「=見出し」（見出しの段落は捨てる）か「>書き出し」（その段落から新しい部）で指定する。
# 章のない作品は場面の切れ目で部に分けるため、書き出しの文字列で区切る
BOOKS = {
    'jekyll-hyde': {
        'src': 'source/pg43.txt',
        'en': 'source/en',
        'ja': 'source/ja',
        'startAfter': 'HENRY JEKYLL’S FULL STATEMENT OF THE CASE',
        'chapters': [
            ('=STORY OF THE DOOR', 'STORY OF THE DOOR', '戸口の話'),
            ('=SEARCH FOR MR. HYDE', 'SEARCH FOR MR. HYDE', 'ハイド氏を探して'),
            ('=DR. JEKYLL WAS QUITE AT EASE', 'DR. JEKYLL WAS QUITE AT EASE', 'ジキル博士はすっかりくつろいでいた'),
            ('=THE CAREW MURDER CASE', 'THE CAREW MURDER CASE', 'カルー殺人事件'),
            ('=INCIDENT OF THE LETTER', 'INCIDENT OF THE LETTER', '手紙の一件'),
            ('=INCIDENT OF DR. LANYON', 'INCIDENT OF DR. LANYON', 'ラニョン博士の一件'),
            ('=INCIDENT AT THE WINDOW', 'INCIDENT AT THE WINDOW', '窓辺の出来事'),
            ('=THE LAST NIGHT', 'THE LAST NIGHT', '最後の夜'),
            ('=DR. LANYON’S NARRATIVE', 'DR. LANYON’S NARRATIVE', 'ラニョン博士の手記'),
            ('=HENRY JEKYLL’S FULL STATEMENT OF THE CASE', 'HENRY JEKYLL’S FULL STATEMENT OF THE CASE',
             'ヘンリー・ジキルによる事件の全容の陳述'),
        ],
    },
    'canterville': {
        'src': 'source/canterville/pg14522.txt',
        'startAfter': '"THE MOON CAME OUT FROM BEHIND A CLOUD"',
        'chapters': [
            ('=I', 'Chapter I', '幽霊屋敷を買ったアメリカ公使'),
            ('=II', 'Chapter II', '幽霊、初めて現れる'),
            ('=III', 'Chapter III', '幽霊の逆襲'),
            ('=IV', 'Chapter IV', '幽霊、寝こむ'),
            ('=V', 'Chapter V', 'ヴァージニアと幽霊'),
            ('=VI', 'Chapter VI', 'ヴァージニアが消えた夜'),
            ('=VII', 'Chapter VII', '葬列と宝石'),
        ],
    },
    'bartleby': {
        'src': 'source/bartleby/pg11231.txt',
        'startAfter': 'by Herman Melville',
        'chapters': [
            ('>I am a rather elderly man.', 'The Narrator and His Office', '語り手と事務所の面々'),
            ('>After a few words touching his qualifications', 'I Would Prefer Not To', '「しないほうがいいのですが」'),
            ('>Some days passed, the scrivener being employed', 'Passive Resistance', '消極的な抵抗'),
            ('>Now, one Sunday morning', 'Sunday at the Office', '日曜日の事務所'),
            ('>The next day I noticed that Bartleby did nothing', 'No More Copying', '写字をやめる'),
            ('>I was now in such a state', 'The Narrator Moves Out', '事務所を移す'),
            ('>All is over with him', 'The New Tenants', '新しい借り手たち'),
            ('>When again I entered my office, lo', 'The Tombs', '「墓場」と呼ばれる監獄'),
        ],
    },
    'sleepy-hollow': {
        'src': 'source/sleepy-hollow/pg41.txt',
        'startAfter': 'by Washington Irving',
        'drop': ['THE END.'],
        'chapters': [
            ('>FOUND AMONG THE PAPERS', 'Sleepy Hollow', 'まどろみの谷'),
            ('>In this by-place of nature', 'Ichabod Crane', '教師イカボッド・クレーン'),
            ('>Among the musical disciples', 'Katrina Van Tassel', '富農の娘カトリーナ'),
            ('>Among these, the most formidable', 'Brom Bones', '恋敵ブロム・ボーンズ'),
            ('>All was now bustle and hubbub', 'The Frolic', 'ヴァン・タッセル家の宴'),
            ('>This neighborhood, at the time', 'Tales of the Headless Horseman', '首なし騎士の怪談'),
            ('>It was the very witching time', 'The Ride Home', '真夜中の帰り道'),
            ('>The next morning the old horse', 'The Disappearance', '消えた教師'),
            ('=POSTSCRIPT.', 'Postscript', '追記'),
        ],
    },
}


def book_dirs(book_id):
    book = BOOKS[book_id]
    en = ROOT / book.get('en', f'source/{book_id}/en')
    ja = ROOT / book.get('ja', f'source/{book_id}/ja')
    return en, ja


def read_paragraphs(book):
    text = (ROOT / book['src']).read_text(encoding='utf-8')
    # 挿絵の説明は本文ではないので除く
    text = re.sub(r'\[Illustration[^\]]*\]', '', text)
    lines = text.split('\n')
    end = next(i for i, l in enumerate(lines) if l.startswith('*** END OF'))
    start = next(i for i, l in enumerate(lines) if l.strip() == book['startAfter'])
    body = '\n'.join(lines[start + 1:end])
    paras = [re.sub(r'\s*\n\s*', ' ', p).strip() for p in re.split(r'\n\s*\n', body)]
    # 「THE END.」のような結びの印は本文として訳さない
    return [p for p in paras if p and p not in book.get('drop', [])]


def read_chapters(book):
    paras = read_paragraphs(book)
    if not book['chapters']:
        return [paras]
    starts = []
    for marker, _, _ in book['chapters']:
        kind, key = marker[0], marker[1:]
        i = next(i for i, p in enumerate(paras) if (p == key if kind == '=' else p.startswith(key)))
        starts.append((i, kind))
    chapters = []
    for n, (i, kind) in enumerate(starts):
        stop = starts[n + 1][0] if n + 1 < len(starts) else len(paras)
        chapters.append(paras[i + 1 if kind == '=' else i:stop])
    return chapters


def dump(book_id, chapters):
    out, _ = book_dirs(book_id)
    out.mkdir(parents=True, exist_ok=True)
    for n, paras in enumerate(chapters, 1):
        text = '\n'.join(f'[{i}] {p}' for i, p in enumerate(paras, 1))
        (out / f'ch{n:02d}.txt').write_text(text + '\n', encoding='utf-8')
        print(f'ch{n:02d}: {len(paras)} paragraphs, {sum(len(p.split()) for p in paras)} words')


def read_ja(path):
    ja = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\[(\d+)\]\s*(.+)', line)
        if m:
            ja[int(m.group(1))] = m.group(2).strip()
    return ja


def build(book_id, chapters):
    _, ja_dir = book_dirs(book_id)
    out = ROOT / 'data' / book_id
    out.mkdir(parents=True, exist_ok=True)
    toc = []
    for n, paras in enumerate(chapters, 1):
        ja = read_ja(ja_dir / f'ch{n:02d}.txt')
        missing = [i for i in range(1, len(paras) + 1) if i not in ja]
        extra = [i for i in ja if i > len(paras)]
        if missing or extra:
            sys.exit(f'{book_id} ch{n:02d}: 訳が足りない段落 {missing} / 余分な段落 {extra}')
        _, en_title, ja_title = BOOKS[book_id]['chapters'][n - 1]
        data = {
            'no': n,
            'titleEn': en_title,
            'titleJa': ja_title,
            'paragraphs': [{'en': p, 'ja': ja[i]} for i, p in enumerate(paras, 1)],
        }
        (out / f'ch{n:02d}.json').write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        toc.append({'no': n, 'titleEn': en_title, 'titleJa': ja_title, 'paragraphs': len(paras),
                    'words': sum(len(p.split()) for p in paras)})
    (out / 'toc.json').write_text(json.dumps(toc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(book_id, 'ok', [t['paragraphs'] for t in toc])


if __name__ == '__main__':
    action, target = sys.argv[1], sys.argv[2]
    for bid in (BOOKS if target == 'all' else [target]):
        {'dump': dump, 'build': build}[action](bid, read_chapters(BOOKS[bid]))
