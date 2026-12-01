# ジキルとハイド 対訳

R・L・スティーヴンソン『Strange Case of Dr Jekyll and Mr Hyde』（1886年）の英文と日本語訳を、段落ごとに並べて読む英語学習用のPWAです。

- 全10章・339段落。表示は「対訳」「英文のみ」「訳を隠す（タップで表示）」の3通り。
- 読んでいた章と段落を覚え、目次から続きを開けます。

## 出典
- 英文：Project Gutenberg #43（パブリックドメイン）。`source/pg43.txt`
- 日本語訳：このアプリのための新訳。〔 〕は訳注。

## データの作り方
1. 訳は `source/ja/chNN.txt` に `[段落番号] 訳文` の形で1段落1行で書く。
2. `python3 tools/build_data.py build` で `data/*.json` を作る（英文と段落数が合わなければ止まる）。
3. データを変えたら `sw.js` の `CACHE_NAME` の番号を上げる。

## ローカル確認
```bash
python3 -m http.server 8000
open http://localhost:8000
```
