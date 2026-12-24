<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <b>日本語</b> · <a href="README.ko.md">한국어</a></sub></p>

<p><img alt="狐の耳の女の子が夜の水辺で、岩ほどもある赤い毛糸玉に座って麺を食べながら、頭の上に吊られた光る大きな紙を見上げています。紙には「山みたいに大きな靴下を、家族で繕う。」と書いた黄色い紙と、設定と、そこから描いた絵。「もう片方も。」と書いた黄色い紙が落ちてきます。" src="assets/underlight/front-ja.jpg" width="100%"></p>

# Underlight Sketchiii

**いつもの AI に、絵を描く机を。**

「山のように大きな靴下を繕う家族」のように、見たい絵をひとこと書きます。どの瞬間を描くか、光はどこから差すか、だれがどこに立つか。そこから先はいつもの AI が考えて、画像モデルにいちばん伝わりやすい英語にします。絵の出来は、この文章に大きく左右されます。描くのは、あなたのグラフィックボードです。直したい所があれば、AI に言うか、自分で直します。つまみを動かす、ランプの位置を変える、気になる所を丸で囲む、といったやり方です。

作業をするのは、チャットの横に開いておくブラウザーのページです。画面では「机」と呼んでいます。AI は入っていないので、Claude、Codex、Gemini CLI など、いま使っている AI をつなぎます。裏で動いているのは、無料のソフト ComfyUI です。机のテーマは五つ。どれも昼と夜があり、システムに合わせることもできます。自分の色でテーマを作ったり、好きな絵を壁紙にしたりもできます。

<p><img alt="描く。黄色い紙に「山のように大きな靴下を繕う家族」と書いたひとことと、そこから描いた絵。" src="assets/underlight/envelope-draw-ja.webp" width="100%"></p>

このひとことから AI が書いた英語の一部です。

> High on a wooden ladder stands the grandmother in a dark green coat and a white bun, tiny before the wall of wool, and pushes a steel needle as long as an oar through a round patch of dark red wool with both hands. […] It is the last hour of the afternoon in winter: a low golden sun shines from the left edge over the snow […]

<p><img alt="左は AI とのチャット。右のページには、そこで頼んだ絵と、AI がモデルに書いた英語。下にはできることが七つ並んでいます。" src="assets/underlight/beside-ja.webp" width="100%"></p>

<!-- FILM: put the address here -->
<p><a href="assets/underlight/film-ja.webp"><img alt="動画を見る：最初のひとことから印刷したポスターまで、一枚の絵を追う 3～4 分。" src="assets/underlight/film-ja.webp" width="100%"></a><br><sub>動画の中の文字は英語です。</sub></p>

## できること

<p>
  <img alt="線画。靴下の絵と、それを白黒の線画にしたもの。" src="assets/underlight/envelope-lines-ja.webp" width="49%">
  <img alt="着色。線画と、区切りごとに平らな色を置いたもの。" src="assets/underlight/envelope-colour-ja.webp" width="49%">
  <img alt="直す。一か所を黄色い丸で囲んだ絵と、そこだけが変わった絵。" src="assets/underlight/envelope-change-ja.webp" width="49%">
  <img alt="動かす。止まった絵と、風が吹きはじめた同じ絵。" src="assets/underlight/envelope-motion-ja.webp" width="49%">
  <img alt="3D。絵の中の靴下と、少し回して見た靴下の 3D モデル。" src="assets/underlight/envelope-3d-ja.webp" width="49%">
  <img alt="使う。元の絵と、題名と日時を入れたポスター。" src="assets/underlight/envelope-use-ja.webp" width="49%">
</p>

- **描く**：すぐに一枚描くか、先に小さな絵を 32 枚見て選びます。
- **線画**：写真、下描き、完成した絵を、白黒の線画にします。
- **着色**：線画の区切りごとに、平らな色を置きます。色は区切りごとに変えられます。
- **直す**：丸で囲んで、どうしたいかを書きます。ほかの部分は元のままです。51 通りの直しを一度ずつ試して、うまくいったのは 36。服、色、顔はほとんど成功し、物の追加や入れ替えは半分、手と窓の外の景色は一つも成功しませんでした。
- **動かす**：雨、風、髪、光が、数秒のあいだ動きます。
- **3D**：絵の中のものを、回して見たり 3D プリントしたりできるモデルにします。絵に描かれていない裏側は推測です。
- **使う**：題名を入れる、拡大する、印刷所に渡すファイルを作る。

題名の文字は、画像モデルが描いたものではありません。本物のフォントで、日時や場所と一緒に組みます。

<p><img src="assets/underlight/posters-ja.webp" width="100%" alt="ポスターが三枚。「引き潮」は、水の上の木道を歩く女の子と犬。「真夜中のパン屋」は、ひまわりの中で笑う赤い髪の女性。「灯台守の夜」は、雨の中で路面電車を待つ赤いコートの女性。"></p>

## はじめかた

1. [zip をダウンロード](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)（30 MB。ファイル名の agent-genops は、このリポジトリの名前です）して、すべて展開します。
2. `underlight\setup\windows` フォルダーの `Install.bat` をダブルクリックします。初めて見るファイルなので、Windows が確認します。「実行」を押してください。青い画面が出たら「詳細情報」、続けて「実行」を押します。
3. 新しいフォルダーか、いま使っている ComfyUI（0.46 以降）を選んで「ここに入れる」を押します。

管理者の権限はいりません。グラフィックボードのドライバーにも触れません。新しいフォルダーに入れたときは、最後に「机を開く」を押します。いまある ComfyUI に入れたときは、ComfyUI を起動し直して `http://127.0.0.1:8188/underlight/` を開きます。グラフィックボードに合うモデルが一つ、大きさと一緒に出ます。同意するまで、ダウンロードは始まりません。

パソコンを操作できる AI に任せることもできます。次の文を渡すと、入れる前に小さなウィンドウで確認が出ます。

> このパソコンに Underlight Sketchiii を入れてください。手順はここにあります：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**かかる時間**：ほとんどがダウンロードです。ComfyUI が 2.1 GB、いちばん小さいモデルが 5.6 GB。毎秒 10 MB の回線で約 15 分、毎秒 2 MB なら約 1 時間です。ほかの作業は 5 分ほどです。途中で閉じても、次に開いたときに続きから始まります。

**つなげる AI**：「AI をつなぐ」を開くと、Claude、Codex、Cursor、Gemini CLI、opencode、Cline、Zed、VS Code の Copilot などを設定できます。ほかのソフトに MCP の設定があれば、表示される数行をそこにコピーします。チャットだけの AI も使えます。このパソコンのブラウザーで開き、ページの「AI 用にコピー」を押してチャットに貼り、返事をページに貼り戻します。AI なしで、自分で画像モデルに書くこともできます。

画面は日本語、English、简体中文、繁體中文、한국어 で使えます。

## 必要なもの

- 64 ビット版の Windows 11。
- NVIDIA のグラフィックボード。RTX 20 シリーズ以降で、ビデオメモリ（VRAM）8 GB 以上。どちらもタスクマネージャーの「パフォーマンス」で確かめられます。3D は 16 GB でしか試していません。
- パソコンのメモリ 16 GB 以上。モデルによっては 24～32 GB。
- ディスクの空き 15 GB。ComfyUI（入れた後は 4.6 GB）と、いちばん小さいモデル Anima Turbo（5.6 GB）が入ります。ほかのモデルは別です。言葉で絵を直すモデルが 8.4 GB、MOSS-Image Turbo が 13 GB、Krea 2 Turbo が 18.6 GB、動画用の Wan 2.2 は 18～38 GB です。

RTX 5080 では、二枚目から、Anima Turbo が約 2 秒、MOSS-Image Turbo 1.1 が約 3 秒、Krea 2 Turbo が約 5 秒で一枚を描きます。一か所を直すのは約 4 秒。3 秒の動画は、三本まとめて、モデルの読み込みも入れて 2 分 40 秒でした。

どれも Windows 11 と、この一枚のグラフィックボードで試した結果です。「新しい一枚」と「一か所直す」は、使えるビデオメモリを 8 GB に抑えても動きましたが、本物の 8 GB のグラフィックボードでは試していません。Windows 10、AMD、Mac、Linux、ComfyUI のデスクトップ版、Stability Matrix も未確認です。

<p>
  <img alt="床屋の椅子に座ったライオンが、たてがみを乾かしてもらっています。" src="assets/underlight/lion.webp" width="32%">
  <img alt="ランタンに照らされた納屋の雌鶏。影はティラノサウルスで、狐が逃げていきます。" src="assets/underlight/hen.webp" width="32%">
  <img alt="雪だるまが溶けながら、両手でろうそくを雨から守っています。" src="assets/underlight/snowman.webp" width="32%">
</p>

三枚とも RTX 5080 で、MOSS-Image と、Underlight で選べる画風を使って描きました。

## 使ってみると

**ページ、チャット、ComfyUI の数字はいつも同じです。** たとえば CFG は、絵が言葉にどれだけ忠実かを決める数字です。ページで動かしても、チャットで頼んでも、ComfyUI のノードに打ち込んでも、ほかの二か所も変わります。

<p><img alt="同じ CFG 2.3 が三か所に。ページでは黄色、チャットでは AI の返事、ComfyUI ではノードの中。" src="assets/underlight/number-ja.webp" width="100%"></p>

**自分で動かした数字は黄色になります。** AI にもそれが見えていて、変える前にあなたに聞きます。「CFG を AI にまかせる」を押すと、また AI が変えられるようになります。

**ComfyUI のワークフローも見られます。** 「ノードを見る」で開きます。そこから実行しても、送られる内容はページと同じです。

**描けなかったときは、理由が出ます。** たとえば「描いている途中でビデオメモリがいっぱいになりました。絵を小さくするか、グラフィックボードを使うほかのソフトを閉じてください。」その下のボタンは「1088 × 720 で描き直す」です。

**モデルは、聞いてからダウンロードします。** 先に大きさが出ます。このパソコンの別の ComfyUI にもうあるモデルは、ダウンロードし直しません。別のドライブにあるときはコピーします。

## パソコンの外に出るもの

絵はあなたのパソコンで描かれ、そこに残ります。AI に書いたことは、いまと同じように、その AI の会社に送られます。AI が机で読んだものや見た絵も送られます。Underlight がネットにつなぐのは、あなたが頼んだファイルを取るとき、ComfyUI の拡張機能に問題がないか調べるとき、印刷機の色の表を一度だけ取るときです。[接続先の一覧（英語）](PRIVACY.md#what-underlight-sketchiii-asks-the-network-for)

NovelAI を使う機能は、はじめは切ってあります。使うと、書いた言葉が NovelAI に送られ、料金がかかります。Midjourney 用の機能は何も送りません。言葉は自分でコピーします。

## 料金と、絵の使い道

Underlight も ComfyUI も無料で、自分のパソコンで描くのに料金はかかりません。AI の料金はいまのままです。

絵を売ってよいかは、モデルごとに違います。Anima の絵は販売できます。Krea 2 の絵を販売できるのは、年間の収入が 100 万米ドル未満の場合です。試用だけのモデルも少しあります。MiniMax H3 は、米国、EU、英国、韓国では使えません。条件は、モデルごとに一文で「モデル」の一覧に書いてあります。

## アンインストール

`Install.bat` をもう一度開いて「外す」を押すか、AI に頼みます。Underlight のフォルダーが別の場所に移り、AI ソフトに加えた設定も消えます。絵、モデル、一緒に入れた ComfyUI は残ります。それも消すときは、AI に「Underlight を全部消して」と伝えます。先に小さなウィンドウが確認し、「はい」を押すと、絵を「ピクチャ」にコピーして、残りをごみ箱に入れます。AI を使わないときは、ComfyUI を閉じ、残したい絵を別の場所に移してから、最初に選んだフォルダーを削除してください。

<p><img alt="狐の耳の女の子が、通りに渡した紐に R、A、I、N の文字を洗濯物のように干しています。" src="assets/underlight/rain.webp" width="100%"></p>

## ComfyUI を使っている方へ

全部を入れずに、欲しいものだけを加えられます。zip を展開し、`underlight` フォルダーでターミナルを開いて、いまの ComfyUI の Python でこの一行を実行します。題名を入れる機能が入ります。

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

二つのパスは自分の ComfyUI の場所に、`poster` は下の表の名前に替えてください。

| 名前 | 入るもの |
|---|---|
| `poster` | 絵に題名、日時、場所を入れる。文字は本物のフォント |
| `circle` | 丸で囲んだ所を直す |
| `light` | 絵にランプの光をあてる |
| `doctor` | ComfyUI の不調の原因を調べ、直せるものは直す |
| `training` | 自分の絵から画風の LoRA を作る |
| `cards` | 「新しい一枚」と「まず 32 枚」。ワークフローのファイルとして人に渡せます |
| `skills` | 画像モデル向けの書き方をまとめた、AI 用の説明書だけ |

ComfyUI を起動し直すと、`http://127.0.0.1:8188/underlight/` で開きます。どれも約 16 MB で、ページと「新しい一枚」が付いてきます。`skills` は 125 KB の文章だけなので、起動し直す必要はありません。

**学習には、いま使っている学習ツールを使います。** sd-scripts では、40 枚の絵から Anima の画風を、RTX 5080 で 23 分で最後まで学習しました。musubi-tuner では、40 枚の絵で Krea 2 も最後まで学習しました。kohya_ss、ai-toolkit、OneTrainer、DiffSynth-Studio、Fizgig は 30～80 ステップだけ試しました。SimpleTuner、diffusion-pipe は、つながりますがまだ動かしていません。ZenTrainer は、ここからは始めません。それで仕上げた画風は、持ってきて使えます。

全体の仕組みは [ARCHITECTURE](underlight/ARCHITECTURE.md)（英語）にあります。

## 画像モデルをエージェントで動かしている方へ

このリポジトリには、ComfyUI の管理をコーディングエージェントに任せるためのツールと手引きもあります。[英語の README](README.md#for-people-who-run-image-models-with-agents) をご覧ください。

## 参加とライセンス

不具合の報告も変更の提案も歓迎します。手順は [CONTRIBUTING](.github/CONTRIBUTING.md)、セキュリティの問題は [SECURITY](.github/SECURITY.md)、リポジトリに入れてはいけないものは [PRIVACY](PRIVACY.md) にあります（どれも英語）。

ライセンスは [Apache-2.0](LICENSE) です。例外があり、[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) は MIT、[rdbg](lab/rdbg/) は [Apache-2.0](lab/rdbg/LICENSE-APACHE) か [MIT](lab/rdbg/LICENSE-MIT) を選べます。Underlight の書体と一部のコードは[別のライセンス](underlight/NOTICE)です。cwc がワークフローから作ったファイルは、[そのワークフローの作者のもの](underlight/canvas/cwc/LICENSE-OUTPUTS.md)です。
