#!/usr/bin/env python3
"""source/<id>/en/chNN.txt を DeepSeek（llm コマンド経由）に訳させ、source/<id>/ja/chNN.txt に書く。

使い方: python3 tools/translate_deepseek.py <id> [<id> ...] [--model ds-pro] [--jobs 4]
APIキーは llm 側に保存してあるものを使うので、このスクリプトには書かない。
途中で止めても、同じコマンドで続きから再開できる（済んだ塊は .deepseek-work/ に残る）。
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / '.deepseek-work'
# 1回で訳す量の上限。長すぎると返事が途中で切れやすい
CHUNK_WORDS = 2000
RETRIES = 3

NAMES_PROMPT = """あなたは英米文学の翻訳者です。渡された英語の小説本文に出てくる人名・地名・固有の呼び名を拾い、
日本語の定訳や慣例に沿ったカタカナ表記を決めてください。
出力は1行に1つ「英語表記<TAB>日本語表記」だけを書き、説明や前置きは書かないでください。"""

TRANSLATE_PROMPT = """あなたは英米文学の翻訳者です。{author}『{title}』の一部を日本語に訳します。
入力は「[番号] 英文の段落」が1行ずつ並んだものです。

守ること:
- 各段落を、自然で読みやすい日本語の文芸翻訳にする。省略・要約・注釈はしない。
- 出力は入力と同じ番号で「[番号] 訳文」を1段落につき1行。入力にある番号はすべて出し、ほかの行は書かない。
- 段落の中で改行しない。
- 会話は「」で、会話の中の引用は『』で囲む。地の文は原文の語り口に合わせる。
- _xxx_ は原文の強調。訳文でも対応する語を _xxx_ で囲む（アプリが強調表示する）。
- 固有名詞は次の表記にそろえる:
{names}"""


def read_numbered(path):
    out = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\[(\d+)\]\s*(.+)', line.strip())
        if m:
            out[int(m.group(1))] = m.group(2).strip()
    return out


def call_llm(model, system, text):
    # 逐次受信だと本文が空のまま終わる返事があったので、まとめて受け取る
    res = subprocess.run(['llm', '-m', model, '--no-stream', '-s', system], input=text,
                         capture_output=True, text=True, timeout=1800)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip()[:300])
    if not res.stdout.strip():
        raise RuntimeError('返事が空')
    return res.stdout


def make_chunks(paras):
    chunks, cur, words = [], [], 0
    for n, p in paras.items():
        w = len(p.split())
        if cur and words + w > CHUNK_WORDS:
            chunks.append(cur)
            cur, words = [], 0
        cur.append(n)
        words += w
    if cur:
        chunks.append(cur)
    return chunks


def name_table(book, model):
    path = WORK / book['id'] / 'names.tsv'
    if path.exists():
        return path.read_text(encoding='utf-8')
    en_dir = ROOT / 'source' / book['id'] / 'en'
    text = '\n'.join(f.read_text(encoding='utf-8') for f in sorted(en_dir.glob('ch*.txt')))
    # 本1冊ぶんを渡すので返事が空になることがある。何回かやり直す
    for attempt in range(1, RETRIES + 1):
        try:
            out = call_llm(model, NAMES_PROMPT, text)
            break
        except RuntimeError as e:
            print(f'  {book["id"]} 名前表 {attempt}回目 失敗: {e}', file=sys.stderr)
    else:
        raise SystemExit(f'{book["id"]} の名前表を作れませんでした')
    lines = [l.strip() for l in out.splitlines() if '\t' in l]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path.read_text(encoding='utf-8')


def translate_chunk(task):
    model, system, en, nums, dest = task
    if dest.exists():
        return f'済 {dest.name}（前回分）'
    src = '\n'.join(f'[{n}] {en[n]}' for n in nums)
    for attempt in range(1, RETRIES + 1):
        try:
            ja = {}
            for line in call_llm(model, system, src).splitlines():
                m = re.match(r'\s*\[(\d+)\]\s*(.+)', line)
                if m:
                    ja[int(m.group(1))] = m.group(2).strip()
        except Exception as e:  # 通信エラーなどもやり直しの対象にする
            print(f'  {dest.name} {attempt}回目 失敗: {e}', file=sys.stderr)
            continue
        # 番号の抜けや余りがある返事は、段落の取り違えにつながるので採用しない
        if sorted(ja) == nums:
            tmp = dest.with_suffix('.tmp')
            tmp.write_text('\n'.join(f'[{n}] {ja[n]}' for n in nums) + '\n', encoding='utf-8')
            tmp.rename(dest)
            return f'済 {dest.name}'
        print(f'  {dest.name} {attempt}回目 番号が合わない', file=sys.stderr)
    return f'失敗 {dest.name}'


def book_tasks(book, model):
    names = name_table(book, model)
    system = TRANSLATE_PROMPT.format(author=book['author'], title=book['titleJa'], names=names)
    tasks = []
    for en_path in sorted((ROOT / 'source' / book['id'] / 'en').glob('ch*.txt')):
        en = read_numbered(en_path)
        for k, nums in enumerate(make_chunks(en), 1):
            dest = WORK / book['id'] / f'{en_path.stem}_{k:02d}.txt'
            tasks.append((model, system, en, nums, dest))
    return tasks


def merge(book):
    ja_dir = ROOT / 'source' / book['id'] / 'ja'
    ja_dir.mkdir(parents=True, exist_ok=True)
    ok = True
    for en_path in sorted((ROOT / 'source' / book['id'] / 'en').glob('ch*.txt')):
        n_en = len(read_numbered(en_path))
        parts = sorted((WORK / book['id']).glob(f'{en_path.stem}_*.txt'))
        ja = {}
        for p in parts:
            ja.update(read_numbered(p))
        if len(ja) != n_en:
            print(f'{book["id"]} {en_path.stem}: 未完了 {len(ja)}/{n_en}')
            ok = False
            continue
        text = '\n'.join(f'[{n}] {ja[n]}' for n in sorted(ja))
        (ja_dir / en_path.name).write_text(text + '\n', encoding='utf-8')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='+')
    ap.add_argument('--model', default='ds-pro')
    ap.add_argument('--jobs', type=int, default=4)
    args = ap.parse_args()
    meta = {b['id']: b for b in json.loads((ROOT / 'data' / 'books.json').read_text(encoding='utf-8'))}
    books = [meta[i] for i in args.ids]
    # 名前表は本ごとに1回だけ作り、各塊の訳で同じ表記を使わせる
    tasks = [t for b in books for t in book_tasks(b, args.model)]
    print(f'{len(tasks)} 個の塊を訳します（{args.model}, 同時 {args.jobs}）')
    with ThreadPoolExecutor(args.jobs) as ex:
        for msg in ex.map(translate_chunk, tasks):
            print(msg, flush=True)
    if not all([merge(b) for b in books]):
        sys.exit('失敗した塊があります。同じコマンドをもう一度実行すると続きから訳します。')
    print('すべて訳し終えました。次は python3 tools/build_data.py build all')


if __name__ == '__main__':
    main()
