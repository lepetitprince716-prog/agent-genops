<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <b>日本語</b> · <a href="README.ko.md">한국어</a></sub></p>

<p><img alt="狐の耳の女の子が夜の水辺で、岩ほどもある赤い毛糸玉に座って麺を食べながら、頭の上に吊られた光る大きな紙を見上げています。紙には「山みたいに大きな靴下を、家族で繕う。」と書いた黄色い紙と、設定と、そこから描いた絵。「もう片方も。」と書いた黄色い紙が落ちてきます。" src="assets/underlight/front-ja.jpg" width="100%"></p>

# Underlight Sketchiii

**いつもの AI のとなりに、ComfyUI。**

「山のように大きな靴下を繕う家族」のように、見たい絵をひとことで書きます。いつもの AI が細かいところを考えて、画像モデル向けの英語にします。その英語をもとに、無料のソフト ComfyUI が、あなたのグラフィックボードで絵を描きます。直したい所は、AI に言うか、自分で直します。つまみを動かす、ランプを動かす、気になる所を丸で囲む、といったやり方です。

Underlight は、チャットの横に開いておくブラウザーのページです。画面では「机」と呼んでいます。AI は入っていないので、Claude、Codex、Gemini CLI など、いま使っている AI をつなぎます。

<p><img alt="左は AI とのチャット。右のページには、そこで頼んだ絵と、AI がモデルに書いた英語。下にはできることが七つ並んでいます。" src="assets/underlight/beside-ja.webp" width="100%"></p>

<!-- FILM: put the address here -->
<p><a href="assets/underlight/film-ja.webp"><img alt="動画を見る：最初のひとことから印刷したポスターまで、一枚の絵を追う 3～4 分。" src="assets/underlight/film-ja.webp" width="100%"></a><br><sub>動画の中の文字は英語です。</sub></p>

## できること

<p>
  <img alt="描く。黄色い紙のひとこと「山のように大きな靴下を繕う家族」と、そこから描いた絵。" src="assets/underlight/envelope-draw-ja.webp" width="824">
  <img alt="線画。靴下の絵と、それを白黒の線画にしたもの。" src="assets/underlight/envelope-lines-ja.webp" width="410">
  <img alt="着色。線画と、区切りごとに一色ずつ塗ったもの。" src="assets/underlight/envelope-colour-ja.webp" width="410">
  <img alt="直す。一か所を黄色い丸で囲んだ絵と、そこだけが変わった絵。" src="assets/underlight/envelope-change-ja.webp" width="410">
  <img alt="動かす。止まった絵と、風が吹きはじめた同じ絵。" src="assets/underlight/envelope-motion-ja.webp" width="410">
  <img alt="3D。絵の中の靴下と、少し回して見た靴下の 3D モデル。" src="assets/underlight/envelope-3d-ja.webp" width="410">
  <img alt="使う。元の絵と、題名と日時を入れたポスター。" src="assets/underlight/envelope-use-ja.webp" width="410">
</p>

- **描く**：ひとことから一枚描きます。先に小さな絵を 32 枚見て、気に入ったものを選ぶこともできます。
- **線画**：写真、下描き、完成した絵を、白黒の線画にします。
- **着色**：線画の区切りごとに、一色ずつ塗ります。さわった所の色を変えられます。
- **直す**：丸で囲んで、どうしたいかを書きます。ほかの部分は元のままです。51 通りの直しを一度ずつ試して、うまくいったのは 36 でした。服、色、顔はほとんど成功し、物の追加や入れ替えは半分、手と窓の外の景色は一つも成功しませんでした。
- **動かす**：雨、風、髪、光が、数秒のあいだ動きます。
- **3D**：絵の中のものを、回して見たり 3D プリントしたりできるモデルにします。絵に描かれていない裏側は推測です。
- **使う**：題名を入れたり、拡大したり、印刷所に渡すファイルを作ったりできます。

題名の文字は、画像モデルが描いたものではありません。本物のフォントで、日時や場所と一緒に組みます。

<p><img src="assets/underlight/posters-ja.webp" width="100%" alt="ポスターが三枚。「引き潮」は、水の上の木道を歩く女の子と犬。「真夜中のパン屋」は、ひまわりの中で笑う赤い髪の女性。「灯台守の夜」は、雨の中で路面電車を待つ赤いコートの女性。"></p>

## はじめかた

1. [zip をダウンロード](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)して、すべて展開します（30 MB、名前はこのリポジトリと同じ agent-genops）。
2. `underlight\setup\windows` フォルダーの `Install.bat` をダブルクリックします。初めて見るファイルなので、Windows が確認します。「実行」を押してください。青い画面が出たら「詳細情報」、続けて「実行」を押します。
3. 新しいフォルダーか、いま使っている ComfyUI（0.46 以降）を選んで「ここに入れる」を押します。

管理者の権限はいらず、グラフィックボードのドライバーにも触れません。新しいフォルダーなら、最後に「机を開く」を押します。いまある ComfyUI なら、起動し直して `http://127.0.0.1:8188/underlight/` を開きます。グラフィックボードに合うモデルが一つ、大きさと一緒に出ます。同意するまで、ダウンロードは始まりません。

パソコンを操作できる AI にも任せられます。次の文を渡すと、入れる前に小さなウィンドウで確認が出ます。

> このパソコンに Underlight Sketchiii を入れてください。手順はここにあります：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**かかる時間**：ほとんどがダウンロードです。ComfyUI が 2.1 GB、いちばん小さいモデルが 5.6 GB。毎秒 10 MB の回線で約 15 分、毎秒 2 MB なら約 1 時間、ほかの作業は 5 分ほどです。途中で閉じても、次は続きから始まります。

**つなげる AI**：「AI をつなぐ」を開くと、Claude、Codex、Cursor、Gemini CLI、opencode、Cline、Zed、VS Code の Copilot などを設定できます。ほかのソフトに MCP の設定があれば、表示される数行をそこにコピーします。チャットだけの AI も使えます。このパソコンのブラウザーで開き、ページの「AI 用にコピー」を押してチャットに貼り、返事をページに貼り戻します。AI なしで、画像モデルに渡す文を自分で書くこともできます。

画面は日本語、English、简体中文、繁體中文、한국어 で使えます。

## 必要なもの

- 64 ビット版の Windows 11。
- NVIDIA のグラフィックボード。RTX 20 シリーズ以降で、ビデオメモリ（VRAM）8 GB 以上。どちらもタスクマネージャーの「パフォーマンス」で確かめられます。3D は 16 GB でしか試していません。
- パソコンのメモリ 16 GB 以上。モデルによっては 24 GB か 32 GB。
- ディスクの空き 15 GB。ComfyUI（入れた後は 4.6 GB）と、いちばん小さいモデル Anima Turbo（5.6 GB）が入ります。ほかのモデルは別です。MOSS-Image Turbo が 13 GB、Krea 2 Turbo が 18.6 GB、動画用の Wan 2.2 が 18～38 GB です。

RTX 5080 では、二枚目から、Anima Turbo が約 2 秒、MOSS-Image Turbo 1.1 が約 3 秒、Krea 2 Turbo が約 5 秒で一枚を描きます。一か所を直すのは約 4 秒。3 秒の動画は、三本まとめて、モデルの読み込みも入れて 2 分 40 秒でした。

どれも Windows 11 と、この一枚のグラフィックボードで試した結果です。「新しい一枚」と「一か所直す」は、使えるビデオメモリを 8 GB に抑えても動きましたが、本物の 8 GB のグラフィックボードでは試していません。Windows 10、AMD、Mac、Linux、ComfyUI のデスクトップ版、Stability Matrix も未確認です。

<p>
  <img alt="床屋の椅子に座ったライオンが、たてがみを乾かしてもらっています。" src="assets/underlight/lion.webp" width="270">
  <img alt="ランタンに照らされた納屋の雌鶏。影はティラノサウルスで、狐が出ていきます。" src="assets/underlight/hen.webp" width="270">
  <img alt="雪だるまが溶けながら、両手でろうそくを雨から守っています。" src="assets/underlight/snowman.webp" width="270">
</p>

三枚とも RTX 5080 で、MOSS-Image と Underlight の画風を使って描きました。

## 使ってみると

**ページ、チャット、ComfyUI の数字はいつも同じです。** たとえば CFG は、絵が言葉にどれだけ忠実かを決める数字です。ページで動かしても、チャットで頼んでも、ComfyUI のノードに打ち込んでも、ほかの二か所も変わります。

<p><img alt="同じ CFG 2.3 が三か所に。ページでは黄色、チャットでは AI の返事、ComfyUI ではノードの中。" src="assets/underlight/number-ja.webp" width="100%"></p>

**自分で動かした数字は黄色になります。** AI にもそれが見えていて、変える前にあなたに聞きます。「CFG を AI にまかせる」を押すと、また AI が変えられるようになります。

**ComfyUI のワークフローも見られます。** 「ノードを見る」で開きます。そこから実行しても、送られる内容はページと同じです。

**描けなかったときは、理由が出ます。** たとえば「描いている途中でビデオメモリがいっぱいになりました。絵を小さくするか、グラフィックボードを使うほかのソフトを閉じてください。」と出て、その下のボタンは「1088 × 720 で描き直す」です。

**モデルは、あなたに聞いてからダウンロードします。** 先に大きさが出ます。このパソコンの別の ComfyUI にもうあるモデルは、ダウンロードし直しません。別のドライブにあるときはコピーします。

## パソコンの外に出るもの

絵はあなたのパソコンで描かれ、そこに残ります。AI に書いたことと、AI が机で読んだものや見た絵は、いまと同じように、その AI の会社に送られます。Underlight がネットにつなぐのは、あなたが頼んだファイルを取るとき、ComfyUI の拡張機能に問題がないか調べるとき、印刷機の色の表を一度だけ取るときです。[接続先の一覧（英語）](PRIVACY.md#what-underlight-sketchiii-asks-the-network-for)

NovelAI を使う機能は、はじめはオフです。使うと、書いた言葉が NovelAI に送られ、そこで絵が描かれて料金がかかります。Midjourney 用の機能は何も送りません。言葉は自分でコピーします。

## 料金と、絵の使い道

Underlight も ComfyUI も無料で、自分のパソコンで描くのに料金はかかりません。AI の料金はいまのままです。

モデルはそれぞれの作者のもので、利用条件も違います。Anima の絵は販売できます。Krea 2 の絵は、年間の収入が 100 万米ドル未満なら販売できます。Qwen-Image 2.1 Turbo は研究と試用だけに使えます。どのモデルの条件も、「モデル」の一覧に短く書いてあります。

## アンインストール

`Install.bat` をもう一度開いて「外す」を押します。Underlight のフォルダーは名前を変えて残り、AI ソフトに加えた設定は消えます。絵、モデル、一緒に入れた ComfyUI は残ります。その ComfyUI ごと消すときは、「外す」ではなく AI に頼みます。小さなウィンドウで確認が出て、絵を「ピクチャ」にコピーしてから、残りをごみ箱に入れます。

<p><img alt="狐の耳の女の子が、通りに渡した紐に R、A、I、N の文字を洗濯物のように干しています。" src="assets/underlight/rain.webp" width="100%"></p>

## ComfyUI をもう使っている方へ

欲しいものだけを加えられます。zip を展開し、`underlight` フォルダーでターミナルを開いて、いまの ComfyUI の Python でこの一行を実行します。題名を入れる機能が入ります。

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

ComfyUI を起動し直すと、`http://127.0.0.1:8188/underlight/` で開きます。どれも約 16 MB で、ページと「新しい一枚」が付いてきます。`skills` は約 125 KB の文章だけで、起動し直しはいりません。

**学習には、いま使っている学習ツールを使います。** sd-scripts では、40 枚の絵から Anima の画風を、RTX 5080 で 23 分で最後まで学習しました。kohya_ss、musubi-tuner、ai-toolkit、Fizgig は 30～80 ステップだけ試しました。OneTrainer、SimpleTuner、diffusion-pipe は、つながりますがまだ動かしていません。あとの二つには Linux が必要です。

全体の仕組みは [ARCHITECTURE](underlight/ARCHITECTURE.md)（英語）にあります。

## 画像モデルをエージェントで動かしている方へ

ComfyUI の管理をコーディングエージェントに任せるツールと手引きもあります。[英語の README](README.md#for-people-who-run-image-models-with-agents) をご覧ください。

## 参加とライセンス

不具合の報告も変更の提案も歓迎します。手順は [CONTRIBUTING](.github/CONTRIBUTING.md)、セキュリティの問題は [SECURITY](.github/SECURITY.md)、変更のたびに行う個人情報や API キーの検査は [PRIVACY](PRIVACY.md) へ。

ライセンスは [Apache-2.0](LICENSE) です。ただし [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) は MIT、[rdbg](lab/rdbg/) は Apache-2.0 か MIT の好きなほう、Underlight の書体と一部のコードは[別のライセンス](underlight/NOTICE)です。cwc が作ったファイルは[元のワークフローの持ち主](underlight/canvas/cwc/LICENSE-OUTPUTS.md)のものです。
