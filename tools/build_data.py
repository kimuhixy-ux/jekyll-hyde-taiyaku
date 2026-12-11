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
    'usher': {
        'src': 'source/usher/pg932.txt',
        'startAfter': 'The Fall of the House of Usher',
        'chapters': [
            ('>Son coeur est un luth', 'The Arrival', '屋敷に着く'),
            ('>Upon my entrance, Usher rose', 'Roderick and Madeline', 'ロデリックとマデライン'),
            ('>I shall ever bear about me', 'The Haunted Palace', '魔の宮殿'),
            ('>Our books--the books', 'The Entombment', '仮の埋葬'),
            ('>And now, some days of bitter grief', 'The Night of the Storm', '嵐の夜'),
            ('>The antique volume which I had taken up', 'The Mad Trist', '「狂える会合」'),
        ],
    },
    'yellow-wallpaper': {
        'src': 'source/yellow-wallpaper/pg1952.txt',
        'startAfter': 'By Charlotte Perkins Gilman',
        'chapters': [
            ('>It is very seldom that mere ordinary people', 'The Colonial Mansion', '植民地時代の屋敷'),
            ('>We have been here two weeks', 'Two Weeks Later', '二週間後'),
            ('>Well, the Fourth of July is over!', 'After the Fourth of July', '独立記念日のあと'),
            ('>I don’t know why I should write this.', 'The Woman Behind the Pattern', '模様の奥の女'),
            ('>On a pattern like this, by daylight', 'The Yellow Smell', '黄色いにおい'),
            ('>I really have discovered something at last.', 'The Creeping Woman', '這う女'),
            ('>Hurrah! This is the last day', 'The Last Day', '最後の日'),
        ],
    },
    'speckled-band': {
        'src': 'source/speckled-band/speckled-band.txt',
        'startAfter': 'VIII. THE ADVENTURE OF THE SPECKLED BAND',
        'chapters': [
            ('>On glancing over my notes', 'A Client at Dawn', '早朝の依頼人'),
            ('>“My name is Helen Stoner', 'Helen Stoner’s Story', 'ヘレン・ストーナーの話'),
            ('>“I could not sleep that night.', 'The Speckled Band', '「まだらの紐」'),
            ('>“And what do you think of it all, Watson?”', 'Dr. Grimesby Roylott', 'グリムズビー・ロイロット博士'),
            ('>At Waterloo we were fortunate', 'Stoke Moran', 'ストーク・モラン屋敷'),
            ('>I had never seen my friend’s face so grim', 'At the Crown Inn', 'クラウン亭にて'),
            ('>About nine o’clock the light among the trees', 'The Vigil', '闇の中の寝ずの番'),
            ('>Such are the true facts', 'The Solution', '事件の真相'),
        ],
    },
    'owl-creek': {
        'src': 'source/owl-creek/pg375.txt',
        'startAfter': 'THE MILLENNIUM FULCRUM EDITION, 1988',
        # 第III節は長いので、川を逃れて森を歩き出すところで二つに分ける
        'chapters': [
            ('=I', 'The Bridge', '橋の上で'),
            ('=II', 'Peyton Farquhar', 'ペイトン・ファーカー'),
            ('=III', 'The Fall', '落下'),
            ('>All that day he traveled', 'The Way Home', '家路'),
        ],
    },
    'gift-of-the-magi': {
        'src': 'source/gift-of-the-magi/pg7256.txt',
        'startAfter': 'by O. Henry',
        'chapters': [
            ('>One dollar and eighty-seven cents.', 'One Dollar and Eighty-Seven Cents', '一ドル八十七セント'),
            ('>Where she stopped the sign read', 'Twenty Dollars', '二十ドル'),
            ('>The door opened and Jim stepped in', 'The Gifts', '贈り物'),
        ],
    },
    'monkeys-paw': {
        'src': 'source/monkeys-paw/pg12122.txt',
        'startAfter': 'THE MONKEY’S PAW',
        'chapters': [
            ('=I.', 'The Visitor from India', 'インド帰りの客'),
            ('=II.', 'Two Hundred Pounds', '二百ポンド'),
            ('=III.', 'The Third Wish', '三つ目の願い'),
        ],
    },
    # 以下の10作品は短編集などから本文だけを抜き出し、@@BODY@@ の印から読む
    'young-goodman-brown': {
        'src': 'source/young-goodman-brown/young-goodman-brown.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>Young Goodman Brown came forth', 'Into the Forest', '森へ'),
            ('>Accordingly the young man turned aside', 'Familiar Faces', '見知った顔'),
            ('>In the interval of silence he stole forward', 'The Witch-Meeting', '森の集会'),
        ],
    },
    'desirees-baby': {
        'src': 'source/desirees-baby/desirees-baby.txt',
        'startAfter': '@@BODY@@',
        # 場面転換の「* * *」を最後の部の区切りに使う
        'chapters': [
            ('>As the day was pleasant', 'Désirée', 'デジレ'),
            ('>When the baby was about three months old', 'The Baby', '赤ん坊'),
            ('=*       *       *       *       *', 'The Bonfire', 'かがり火'),
        ],
    },
    'to-build-a-fire': {
        'src': 'source/to-build-a-fire/to-build-a-fire.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>Day had broken cold and grey', 'Seventy-Five Below', '零下七十五度'),
            ('>At twelve o’clock the day was at its brightest', 'The First Fire', '最初の火'),
            ('>When all was ready, the man reached', 'The Second Fire', '二度目の火'),
        ],
    },
    'open-window': {
        'src': 'source/open-window/open-window.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>“My aunt will be down presently', 'The Open Window', '開いた窓'),
        ],
    },
    'hadleyburg': {
        'src': 'source/hadleyburg/hadleyburg.txt',
        'startAfter': '@@BODY@@',
        # 第III節は長いので、見知らぬ男の最後の文書が読まれるところで二つに分ける
        'chapters': [
            ('=I.', 'The Stranger’s Sack', '見知らぬ男の袋'),
            ('=II.', 'The Letters', '手紙'),
            ('=III.', 'The Town-Hall Meeting', '町会堂の集会'),
            ('>The Chair. “Order! I now offer', 'The Last Document', '最後の文書'),
            ('=IV.', 'Richards’s Confession', 'リチャーズの告白'),
        ],
    },
    'man-who-would-be-king': {
        'src': 'source/man-who-would-be-king/man-who-would-be-king.txt',
        'startAfter': '@@BODY@@',
        'drop': ['*     *     *     *     *     *     *     *'],
        'chapters': [
            ('>“Brother to a Prince', 'Two Loafers', '二人の流れ者'),
            ('>It was in that season, and a remarkably evil season', 'The Contract', '契約'),
            ('>The wheel of the world swings', 'Carnehan Returns', 'カーナハンの帰還'),
            ('>“I wasn’t King,” said Carnehan.', 'King of Kafiristan', 'カフィリスタンの王'),
            ('>“But getting a wife was not as easy', 'The Fall', '没落'),
        ],
    },
    'country-of-the-blind': {
        'src': 'source/country-of-the-blind/country-of-the-blind.txt',
        'startAfter': '@@BODY@@',
        'drop': ['*       *       *       *       *'],
        'chapters': [
            ('>Three hundred miles and more', 'The Lost Valley', '忘れられた谷'),
            ('>He was awakened by the singing of birds', 'Nunez', 'ヌニェス'),
            ('>Four days passed, and the fifth', 'The King of the Blind', '盲人の国の王'),
            ('>There came a time when Nunez thought', 'Medina-saroté', 'メディナ＝サロテ'),
        ],
    },
    'araby': {
        'src': 'source/araby/araby.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>North Richmond Street', 'Mangan’s Sister', 'マンガンの姉'),
            ('>On Saturday morning I reminded my uncle', 'The Bazaar', 'バザー'),
        ],
    },
    'signal-man': {
        'src': 'source/signal-man/signal-man.txt',
        'startAfter': '@@BODY@@',
        'drop': ['* * * * *'],
        'chapters': [
            ('>“HALLOA!', 'The Cutting', '切り通し'),
            ('>Punctual to my appointment', 'The Spectre', '幽霊'),
            ('>Unable to overcome a feeling', 'The Warning', '警告'),
        ],
    },
    'garden-party': {
        'src': 'source/garden-party/garden-party.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>And after all the weather was ideal', 'Preparations', '支度'),
            ('>“There’s been a horrible accident,” said Cook.', 'The Accident', '事故'),
            ('>And the perfect afternoon slowly ripened', 'The Basket', 'かご'),
        ],
    },
    'tell-tale-heart': {
        'src': 'source/tell-tale-heart/tell-tale-heart.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>True!—nervous', 'The Tell-Tale Heart', '告げ口心臓'),
        ],
    },
    'red-headed-league': {
        'src': 'source/red-headed-league/red-headed-league.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>I had called upon my friend', 'The Pawnbroker', '質屋の依頼人'),
            ('>“Well, it is just as I have been telling you', 'The League', '赤毛組合'),
            ('>“As far as you are personally concerned', 'Saxe-Coburg Square', 'サックス・コバーグ・スクエア'),
            ('>It was a quarter-past nine when I started', 'The Vault', '地下室'),
        ],
    },
    'rip-van-winkle': {
        'src': 'source/rip-van-winkle/rip-van-winkle.txt',
        'startAfter': '@@BODY@@',
        'drop': ['A POSTHUMOUS WRITING OF DIEDRICH KNICKERBOCKER.'],
        'chapters': [
            ('>By Woden, God of Saxons', 'The Village', '村'),
            ('>In a long ramble of the kind', 'The Mountain', '山の中'),
            ('>On waking, he found himself', 'Twenty Years After', '二十年後'),
        ],
    },
    'happy-prince': {
        'src': 'source/happy-prince/happy-prince.txt',
        'startAfter': '@@BODY@@',
        'drop': ['The Happy Prince.'],
        'chapters': [
            ('>HIGH above the city', 'The Swallow', 'ツバメ'),
            ('>“To-night I go to Egypt,”', 'The Sapphire Eyes', 'サファイアの目'),
            ('>All the next day he sat on', 'Winter', '冬'),
        ],
    },
    'rikki-tikki-tavi': {
        'src': 'source/rikki-tikki-tavi/rikki-tikki-tavi.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>At the hole where he went in', 'The Garden', '庭'),
            ('>Teddy carried him off to bed', 'Night in the Bungalow', '夜の屋敷'),
            ('>When morning came he was very stiff', 'Nagaina', 'ナガイナ'),
        ],
    },
    # 冒頭の副題を第I節に含めるため、見出しの I だけは印にせず捨てる
    'open-boat': {
        'src': 'source/open-boat/open-boat.txt',
        'startAfter': '@@BODY@@',
        'drop': ['I'],
        'chapters': [
            ('>A Tale intended to be after the Fact', 'The Boat', '小舟'),
            ('=II', 'The Gull', 'カモメ'),
            ('=III', 'The Lighthouse', '灯台'),
            ('=IV', 'The House of Refuge', '救難所'),
            ('=V', 'The Night', '夜'),
            ('=VI', 'The Soldier of the Legion', '外人部隊の兵士'),
            ('=VII', 'The Surf', '波打ち際'),
        ],
    },
    'outcasts-of-poker-flat': {
        'src': 'source/outcasts-of-poker-flat/outcasts-of-poker-flat.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>As Mr. John Oakhurst', 'The Expulsion', '追放'),
            ('>A horseman slowly ascended', 'The Innocent', '無垢な若者'),
            ('>At midnight the storm abated', 'The Snow', '雪'),
        ],
    },
    'last-leaf': {
        'src': 'source/last-leaf/last-leaf.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>In a little district west', 'Johnsy', 'ジョンジー'),
            ('>Old Behrman was a painter', 'Behrman', 'ベアマン'),
        ],
    },
    'dr-heideggers-experiment': {
        'src': 'source/dr-heideggers-experiment/dr-heideggers-experiment.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>That very singular man', 'The Fountain of Youth', '若返りの泉'),
            ('>With palsied hands', 'Youth Restored', 'よみがえった若さ'),
        ],
    },
    'real-thing': {
        'src': 'source/real-thing/real-thing.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('=I.', 'The Monarchs', 'モナーク夫妻'),
            ('=II.', 'Miss Churm', 'ミス・チャーム'),
            ('=III.', 'The Sittings', 'モデルの仕事'),
            ('=IV.', 'Oronte', 'オロンテ'),
        ],
    },
    'cask-of-amontillado': {
        'src': 'source/cask-of-amontillado/cask-of-amontillado.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>The thousand injuries of Fortunato', 'The Carnival', '謝肉祭の夜'),
            ('>At the most remote end of the crypt', 'The Niche', '地下の壁のくぼみ'),
        ],
    },
    'birthmark': {
        'src': 'source/birthmark/birthmark.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>In the latter part of the last century', 'The Crimson Hand', '赤い手形'),
            ('>The next day Aylmer apprised his wife', 'The Laboratory', '実験室'),
            ('>To dispel the tedium of the hours', 'The Folio', '研究の記録'),
            ('>He conducted her back and took leave', 'The Draught', '最後の薬'),
        ],
    },
    'selfish-giant': {
        'src': 'source/selfish-giant/selfish-giant.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>EVERY afternoon', 'The Garden', '大男の庭'),
            ('>One morning the Giant was lying awake', 'The Little Boy', '小さな男の子'),
        ],
    },
    'eveline': {
        'src': 'source/eveline/eveline.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>She sat at the window', 'At the Window', '窓辺'),
            ('>She stood among the swaying crowd', 'North Wall', '波止場'),
        ],
    },
    'ransom-of-red-chief': {
        'src': 'source/ransom-of-red-chief/ransom-of-red-chief.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>It looked like a good thing', 'The Kidnapping', '誘拐'),
            ('>Just at daybreak, I was awakened', 'Red Chief', '赤い酋長'),
            ('>I walked over to Poplar Cove', 'The Answer', '父親の返事'),
        ],
    },
    'nightingale-and-rose': {
        'src': 'source/nightingale-and-rose/nightingale-and-rose.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>“SHE said that she would dance', 'The Student', '学生の嘆き'),
            ('>So the Nightingale flew over to the Rose-tree that was growing beneath', 'The Red Rose', '赤いばら'),
        ],
    },
    'velveteen-rabbit': {
        'src': 'source/velveteen-rabbit/velveteen-rabbit.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>There was once a velveteen rabbit', 'What Is Real?', '本物ってなに？'),
            ('>That was a wonderful Summer!', 'Summer Days', '夏の日'),
            ('>And then, one day, the Boy was ill.', 'The Fairy Flower', '妖精の花'),
        ],
    },
    'after-twenty-years': {
        'src': 'source/after-twenty-years/after-twenty-years.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>The policeman on the beat', 'After Twenty Years', '二十年後'),
        ],
    },
    'elephants-child': {
        'src': 'source/elephants-child/elephants-child.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>In the High and Far-Off Times', 'Satiable Curtiosity', '知りたがりの子'),
            ('>But it was really the Crocodile', 'The Crocodile', 'ワニ'),
        ],
    },
    'peter-rabbit': {
        'src': 'source/peter-rabbit/peter-rabbit.txt',
        'startAfter': '@@BODY@@',
        'chapters': [
            ('>Once upon a time there were four', 'The Tale of Peter Rabbit', 'ピーターラビットのおはなし'),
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
