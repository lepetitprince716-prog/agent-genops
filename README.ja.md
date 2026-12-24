<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <b>日本語</b> · <a href="README.ko.md">한국어</a></sub></p>

<img alt="狐の耳の女の子が夜の水辺で、岩ほどもある赤い毛糸玉に座って麺を食べています。頭の上には光る大きな紙。山のような靴下を家族で繕う絵と、それを描いた設定が裏から透けて見えます。「もう片方も。」と書いた黄色い紙が落ちてきます。" src="assets/underlight/front-ja.jpg" width="100%">

# Underlight Sketchiii

**いつもの AI のとなりに、ComfyUI。**

見たい絵を、ひとこと書きます。あなたの AI が細かいところを思い描いて、画像モデルが読む英語にします。描くのは、あなたのグラフィックボードです。あと少し、というところで自分の手を入れます。CFG を動かす。ランプの向きを変える。おかしい所を丸で囲む。

AI は入っていません。いつも使っている AI をつないでください。話しているあいだ、絵はそのとなりにあります。

<!-- FILM: put the address here -->
<a href="assets/underlight/film-ja.webp"><img alt="動画を見る：最初のひとことから印刷したポスターまで、一枚の絵を追う 3～4 分。" src="assets/underlight/film-ja.webp" width="100%"></a>

<img alt="左は AI とのチャット。右のページには、そこで頼んだ絵と、AI がモデルに書いた英語と、設定が並んでいます。" src="assets/underlight/beside-ja.webp" width="100%">

## できること

<p>
  <img alt="描く。黄色い紙に書いたひとことと、そこから描いた、山のような靴下を家族で繕う絵。" src="assets/underlight/envelope-draw-ja.webp" width="820">
  <img alt="線画。靴下の絵と、それを白黒の線画にしたもの。" src="assets/underlight/envelope-lines-ja.webp" width="410">
  <img alt="着色。線画と、区切りごとに平らな色を置いたもの。" src="assets/underlight/envelope-colour-ja.webp" width="410">
  <img alt="直す。一か所を黄色い丸で囲んだ絵と、そこだけが変わった絵。" src="assets/underlight/envelope-change-ja.webp" width="410">
  <img alt="動かす。止まった絵と、風が吹きはじめた同じ絵。" src="assets/underlight/envelope-motion-ja.webp" width="410">
  <img alt="3D。絵の中の靴下と、少し回して見た靴下の 3D モデル。" src="assets/underlight/envelope-3d-ja.webp" width="410">
  <img alt="使う。元の絵と、題名と日付を入れたポスター。" src="assets/underlight/envelope-use-ja.webp" width="410">
</p>

- **描く**：ひとことから一枚。小さな絵を 32 枚並べて、気に入ったものを選んで大きく描くこともできます。
- **線画**：写真、下描き、完成した絵を、白黒の線画にします。
- **着色**：線画の区切りごとに、下塗りの色を置きます。
- **直す**：丸で囲んで、どうしたいかを書きます。変わるのは指したもので、ほかはほぼ元のままです。51 の注文のうち、36 は一度で思いどおりになりました。手と、窓の外の景色は苦手です。
- **動かす**：雨、風、髪。絵が数秒の動画になります。
- **3D**：絵の中のものを 3D モデルにします。人の形なら関節もつけられます。
- **使う**：題名と日付を入れてポスターに。印刷用のファイルも作れます。

## はじめかた

1. [zip をダウンロード](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)して、すべて展開します。
2. `underlight\setup\windows` フォルダーの `Install.bat` をダブルクリックします。`Install` とだけ表示されることもあります。Windows が開いてよいか確認してきます。
3. 新しいフォルダーか、いま使っている ComfyUI（0.46 以降）を選んで「ここに入れる」を押します。

終わるとブラウザーが開きます。グラフィックボードに合うモデルが一つ、大きさと一緒に出るので、よければダウンロードしてください。

パソコンを操作できる AI に任せるなら、この文を渡します。

> このパソコンに Underlight Sketchiii を入れてください。手順はここにあります：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**最初の一枚まで**：ComfyUI といちばん小さいモデルで 7.7 GB あります。ダウンロードは毎秒 10 MB の回線で約 15 分、毎秒 2 MB なら約 1 時間。ほかの作業は 5 分ほどです。

**つなげる AI**：Claude、Codex、Cursor、Gemini CLI、Trae などは「つなぐ」を押せば設定されます。Cherry Studio などは、表示される数行を設定に貼ります。ブラウザーで話す AI とは、文をコピーしてやりとりします。AI なしで、自分で書いて描くこともできます。

画面は日本語、English、简体中文、繁體中文、한국어 で使えます。

## 必要なもの

<p>
  <img alt="床屋の椅子に座ったライオンが、たてがみを乾かしてもらっています。" src="assets/underlight/lion.webp" width="270">
  <img alt="ランタンに照らされた納屋の雌鶏。影はティラノサウルスで、狐が逃げていきます。" src="assets/underlight/hen.webp" width="270">
  <img alt="雪だるまが溶けながら、両手でろうそくを雨から守っています。" src="assets/underlight/snowman.webp" width="270">
</p>

| | |
|---|---|
| OS | 64 ビット版の Windows 11 |
| グラフィックボード | NVIDIA の RTX 20 シリーズ以降、ビデオメモリ 8 GB 以上。3D は 16 GB でしか試していません |
| メモリ | 16 GB 以上。モデルによっては 24～32 GB |
| ディスクの空き | ComfyUI を入れるときに 15 GB（入れた後は 4.6 GB）。モデルは別で、いちばん小さい Anima Turbo が 5.6 GB、MOSS-Image Turbo が 13 GB。「一か所直す」は 8.4 GB、「3Dモデルにする」は 9 GB、「動かす」は 38 GB を、使うときに足します |

RTX 5080（16 GB）で測った時間です。モデルを読み込んだ後の、二枚目からの秒数です。

| | |
|---|---|
| 新しい一枚、Anima Turbo | 約 2 秒 |
| 新しい一枚、MOSS-Image Turbo 1.1 | 約 3 秒 |
| 新しい一枚、Krea 2 Turbo | 約 5 秒 |
| 一か所直す | 約 4 秒 |
| 3Dモデルにする | 1 分あまり |

3 秒の動画は、三本まとめて、モデルの読み込みも入れて 2 分 40 秒でした。

「新しい一枚」と「一か所直す」は、同じ RTX 5080 で使えるビデオメモリを 8 GB に抑えても動きました。本物の 8 GB のグラフィックボードでは試していません。Windows 10、RTX 5080 以外のグラフィックボード、ComfyUI のデスクトップ版、Stability Matrix、Mac、AMD、Linux も未確認です。

## 使うと気づく五つのこと

**黄色は、あなたのもの。** あなたが動かした数字は黄色になります。あなたがよいと言うまで、AI はそれを変えられません。

**数字は一つ、変える場所は三つ。** CFG は、ページで動かしても、チャットで頼んでも、ComfyUI のノードに打ち込んでも、三か所とも同じ数字になります。

**ページの裏には、ComfyUI のワークフロー。** 「ノードを見る」で開きます。そこから実行しても、送られる内容はページと同じです。

<img alt="同じ CFG 2.3 が三か所に。ページでは黄色、チャットでは AI の返事、ComfyUI ではノードの中。" src="assets/underlight/number-ja.webp" width="100%">

**止まったときは、理由とボタンが出ます。** たとえば「モデルの読み込み中にビデオメモリがいっぱいになりました。」その下のボタンは「ビデオメモリを空けて描き直す」です。

<img alt="ビデオメモリがいっぱいになったという知らせと、その下の「ビデオメモリを空けて描き直す」ボタン。" src="assets/underlight/stopped-ja.webp" width="820">

**モデルは、聞いてからダウンロードします。** このパソコンの別の ComfyUI にもうあるモデルは、ダウンロードし直しません。

## パソコンの外に出るもの

絵はあなたのパソコンで描かれ、そこに残ります。AI に書いたことと、AI が見た絵は、その AI の会社に送られます。Underlight がネットにつなぐのは、あなたが頼んだファイルを取るときと、ノードパックの情報を調べるときです。[接続先の一覧（英語）](PRIVACY.md#what-underlight-sketchiii-asks-the-network-for)

NovelAI を使う機能は、はじめは切ってあります。使うと、書いた言葉が NovelAI に送られ、料金がかかります。

## 料金と、絵の使い道

Underlight も ComfyUI も無料で、自分のパソコンで描くのに料金はかかりません。AI の料金はいまのままです。

絵を売ってよいかは、モデルごとに違います。Anima の絵は販売できます。Krea 2 の絵を販売できるのは、年間の収入が 100 万米ドル未満の場合です。ほかのモデルの条件は「モデル」の一覧にあります。

## やめるとき

`Install.bat` をもう一度開き、「外す」を押します。絵とモデルは残ります。一緒に入れた ComfyUI も残るので、いらなければ最初に選んだフォルダーごと削除してください。残したい絵とモデルは、先に別の場所へ移します。

## 一つだけ使う

<img alt="狐の耳の女の子が、通りに渡した紐に R、A、I、N の文字を洗濯物のように干しています。" src="assets/underlight/rain.webp" width="100%">

いま使っている ComfyUI に、欲しいものだけを入れられます。zip を展開し、`underlight` フォルダーでこの一行を実行します。`E:\ComfyUI_windows_portable` は自分の ComfyUI の場所に、`poster` は下の表の名前に替えてください。

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

| 名前 | 入るもの | 大きさ |
|---|---|---|
| `poster` | 絵に題名、日時、場所を入れる。文字は本物のフォント | 16 MB |
| `circle` | 丸で囲んだ所を直す | 16 MB |
| `light` | 絵にランプの光をあてる | 16 MB |
| `doctor` | ComfyUI の不調の原因を調べ、直せるものは直す | 15 MB |
| `cards` | ひとことから一枚、または小さな絵を 32 枚 | 15 MB |
| `training` | 自分の絵から画風の LoRA を作る | 17 MB |
| `skills` | 画像モデル向けの書き方をまとめた、AI 用の説明書だけ | 120 KB |

ComfyUI を起動し直すと、`http://127.0.0.1:8188/underlight/` で開きます。`skills` にはページがありません。

`training` は、いま使っている学習ツールにつなげます。sd-scripts では、40 枚の絵から Anima の画風を 23 分で最後まで学習しました。kohya_ss、musubi-tuner、ai-toolkit、OneTrainer、DiffSynth-Studio、Fizgig は 30～80 ステップだけ試しました。SimpleTuner、diffusion-pipe、ZenTrainer は、つながりますがまだ動かしていません。

<img alt="夜の納屋で、狐の耳の女の子が樽に座って麺を食べています。黄色い紙が雨のように降ってきます。" src="assets/underlight/noodles.webp" width="100%">

## 画像モデルをエージェントで動かしている方へ

このリポジトリには、ComfyUI の管理をコーディングエージェントに任せるためのツールと手引きもあります。[英語の README](README.md#for-people-who-run-image-models-with-agents) をご覧ください。

## 参加とライセンス

不具合の報告も変更の提案も歓迎します。手順は [CONTRIBUTING](.github/CONTRIBUTING.md)、セキュリティの問題は [SECURITY](.github/SECURITY.md) へ。

ライセンスは [Apache-2.0](LICENSE) です。例外は二つあり、[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) は MIT、[rdbg](lab/rdbg/) は [Apache-2.0](lab/rdbg/LICENSE-APACHE) か [MIT](lab/rdbg/LICENSE-MIT) を選べます。
