<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <b>日本語</b> · <a href="README.ko.md">한국어</a></sub></p>

<p><img alt="狐の耳の女の子が夜の水辺で、岩ほどもある赤い毛糸玉に座って麺を食べながら、頭の上に吊られた光る大きな紙を見上げています。紙に映っているのは、AI をつないだ机です。「山のように大きな靴下を繕う家族」と書いた黄色い紙、「Claude に考えてもらう」のボタン、そこから描いた四枚の絵。「もう片方も。」と書いた黄色い紙が落ちてきます。" src="../../assets/underlight/front-ja.jpg" width="100%"></p>

# Underlight Sketchiii

**いつもの AI に、絵を描く机を。**

「山のように大きな靴下を繕う家族」のように、見たい絵をひとこと書きます。どの瞬間を描くか、光はどこから差すか、だれがどこに立つか。そこから先はいつもの AI が考えて、画像モデルにいちばん伝わりやすい英語にします。絵の出来は、この文章に大きく左右されます。描くのは、あなたのグラフィックボードです。一度に四枚。どのくらい違う四枚にするかは、自分で決められます。気に入った一枚から先は、AI に頼んでも、自分で直してもかまいません。つまみを動かす、ランプの位置を変える、気になる所を丸で囲む、といったやり方です。

作業をするのは、チャットの横に開いておくブラウザーのページです。画面では「机」と呼んでいます。上にひとことを書く紙があり、その下に、これまでに描いた絵がすべて並びます。AI は入っていないので、Claude、Codex、Gemini CLI など、いま使っている AI をつなぎます。ページのボタンを押せば、その AI を呼べます。裏で動いているのは、無料のソフト ComfyUI です。机のテーマは五つ、スキンは手作りとガラスの二つ。昼と夜があり、システムに合わせることもできます。自分の色でテーマを作ったり、好きな絵を壁紙にしたりもできます。

<p><img alt="生成。黄色い紙に「山のように大きな靴下を繕う家族」と書いたひとことと、そこから描いた四枚の絵。近くから、遠くから、靴下の中から、夜空から。" src="../../assets/underlight/envelope-draw-ja.webp" width="100%"></p>

四枚のうち最初の一枚のために、AI が書いた英語の一部です。

> High on a wooden ladder stands the grandmother in a dark green coat and a white bun, tiny before the wall of wool, and pushes a steel needle as long as an oar through a round patch of dark red wool with both hands. […] It is the last hour of the afternoon in winter: a low golden sun shines from the left edge over the snow […]

<p><img alt="左は AI とのチャット。右は机のページで、ひとことを書く紙と、AI が描いたばかりの四枚の絵。下にはできることが七つ並んでいます。" src="../../assets/underlight/beside-ja.webp" width="100%"></p>

<!-- FILM: put the address here -->
<p><a href="../../assets/underlight/film-ja.webp"><img alt="動画を見る：ひとことが一枚の絵になるまでの 1 分。" src="../../assets/underlight/film-ja.webp" width="100%"></a><br><sub>動画の中の文字は英語です。</sub></p>

## できること

<p>
  <img alt="線画。靴下の絵と、それを白黒の線画にしたもの。" src="../../assets/underlight/envelope-lines-ja.webp" width="49%">
  <img alt="着色。線画と、区切りごとに平らな色を置いたもの。" src="../../assets/underlight/envelope-colour-ja.webp" width="49%">
  <img alt="編集。一か所を黄色い丸で囲んだ絵と、そこだけが変わった絵。" src="../../assets/underlight/envelope-change-ja.webp" width="49%">
  <img alt="動画。止まった絵と、風が吹きはじめた同じ絵。" src="../../assets/underlight/envelope-motion-ja.webp" width="49%">
  <img alt="3D。絵の中の靴下と、少し回して見た靴下の 3D モデル。" src="../../assets/underlight/envelope-3d-ja.webp" width="49%">
  <img alt="書き出し。元の絵と、題名と日時を入れたポスター。" src="../../assets/underlight/envelope-use-ja.webp" width="49%">
</p>

- **生成**：ひとことから四枚。よく似た四枚にも、かなり違う四枚にもできます。探しているうちは小さなラフを 20 枚、決まったら 4K で。スマホ、パソコン、ウルトラワイド画面の壁紙も作れます。
- **線画**：写真、下描き、完成した絵を、白黒の線画にします。
- **着色**：線画の区切りごとに、平らな色を置きます。色は区切りごとに変えられます。
- **編集**：丸で囲んで、どうしたいかを書きます。ほかの部分は元のままです。51 通りの修正を一度ずつ試して、うまくいったのは 42 でした。色や顔の変更、物の追加や削除は、ほとんど成功しました。まだ安定しないのは、手（3 回とも失敗）、看板の文字、何もない地面に動物を足すこと（きちんと描けるのは半分ほど）です。
- **動画**：雨、風、髪、光が、数秒のあいだ動きます。
- **3D**：絵の中のものを、回して見たり 3D プリントしたりできるモデルにします。絵に描かれていない裏側は推測です。
- **書き出し**：題名を入れたり、拡大したり、印刷所に渡すファイルを作ったりできます。

題名の文字は、画像モデルが描いたものではありません。本物のフォントで、日時や場所と一緒に組みます。

<p><img src="../../assets/underlight/posters-ja.webp" width="100%" alt="ポスターが三枚。「引き潮」は、水の上の木道を歩く女の子と犬。「真夜中のパン屋」は、ひまわりの中で笑う赤い髪の女性。「灯台守の夜」は、雨の中で路面電車を待つ赤いコートの女性。"></p>

## はじめかた

1. [zip をダウンロード](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)（30 MB。ファイル名の agent-genops は、このリポジトリの名前です）して、すべて展開します。
2. `underlight\setup\windows` フォルダーの `Install.bat` をダブルクリックします。初めて見るファイルなので、Windows が確認します。「実行」を押してください。青い画面が出たら「詳細情報」、続けて「実行」を押します。
3. 新しいフォルダーか、いま使っている ComfyUI（0.46 以降）を選んで「ここに入れる」を押します。

管理者の権限はいりません。グラフィックボードのドライバーにも触れません。新しいフォルダーに入れたときは、最後に「机を開く」を押します。いまある ComfyUI に入れたときは、ComfyUI を起動し直して `http://127.0.0.1:8188/underlight/` を開きます。グラフィックボードに合うモデルが一つ、大きさと一緒に出ます。同意するまで、ダウンロードは始まりません。

パソコンを操作できる AI に任せることもできます。次の文を渡すと、入れる前に小さなウィンドウで確認が出ます。

> このパソコンに Underlight Sketchiii を入れてください。手順はここにあります：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**かかる時間**：ほとんどがダウンロードです。ComfyUI が 2.1 GB、いちばん小さいモデルが 5.6 GB。毎秒 10 MB の回線で約 15 分、毎秒 2 MB なら約 1 時間です。ほかの作業は 5 分ほどです。途中で閉じても、次に開いたときに続きから始まります。

**つなげる AI**：「AI をつなぐ」を開くと、Claude、Codex、Cursor、Gemini CLI、opencode、Cline、Zed、VS Code の Copilot などを設定できます。ほかのソフトに MCP の設定があれば、表示される数行をそこにコピーします。チャットだけの AI も使えます。このパソコンのブラウザーで開き、ページの「AI 用にコピー」を押してチャットに貼り、返事をページに貼り戻します。AI を使わず、自分でプロンプトを書いて描くこともできます。

はじめは、机の上のほうにある「AI をつなぐ」を押し、使っているソフトの横の「つなぐ」を押します。そのソフトは一度閉じて開き直してください。Claude Code なら、新しいセッションを始めるだけです。机にひとこと書いて「Claude に考えてもらう」を押すと、初回はチャットに入った一行を自分で送信します。入っていなければ貼り付けてください。「Underlight の机で、夜の納屋にいる雌鶏を描いて」と AI に頼んでもかまいません。次の日からは、デスクトップにある Underlight のショートカットで開けます。いまある ComfyUI に入れたときは、ComfyUI を起動して同じアドレスを開きます。

画面は日本語、English、简体中文、繁體中文、한국어 で使えます。

## 必要なもの

- 64 ビット版の Windows 11。
- NVIDIA のグラフィックボード。RTX 20 シリーズ以降で、ビデオメモリ（VRAM）8 GB 以上。どちらもタスクマネージャーの「パフォーマンス」で確かめられます。3D は 16 GB でしか試していません。
- パソコンのメモリ 16 GB 以上。モデルによっては 24～32 GB。
- ディスクの空き 15 GB。ComfyUI（入れた後は 4.6 GB）と、いちばん小さいモデル Anima Turbo（5.6 GB）が入ります。ほかのモデルは別です。言葉で絵を直す FLUX.2 klein 4B が 8.4 GB、MOSS-Image Turbo が 13 GB、Krea 2 Turbo が 18.6 GB、動画用の Wan 2.2 は 18～38 GB です。

RTX 5080 では、二枚目から、Anima Turbo が約 2 秒、MOSS-Image Turbo が約 3 秒、Krea 2 Turbo が約 5 秒で一枚を描きます。一か所を直すのは約 4 秒。4K の一枚は、モデルを読み込むところから数えて、MOSS-Image Turbo で約 18 秒、Krea 2 Turbo で約 32 秒。3 秒の動画は、三本まとめて、モデルの読み込みも入れて 2 分 40 秒でした。

どれも Windows 11 と、この一枚のグラフィックボードで試した結果です。「画像生成」と「インペイント」は、使えるビデオメモリを 8 GB に抑えても動きましたが、本物の 8 GB のグラフィックボードでは試していません。Windows 10、AMD、Mac、Linux、ComfyUI のデスクトップ版、Stability Matrix も未確認です。

<p>
  <img alt="床屋の椅子に座ったライオンが、たてがみを乾かしてもらっています。" src="../../assets/underlight/lion.webp" width="32%">
  <img alt="ランタンに照らされた納屋の雌鶏。影はティラノサウルスで、狐が逃げていきます。" src="../../assets/underlight/hen.webp" width="32%">
  <img alt="雪だるまが溶けながら、両手でろうそくを雨から守っています。" src="../../assets/underlight/snowman.webp" width="32%">
</p>

三枚とも RTX 5080 で、MOSS-Image と、Underlight で選べる画風を使って描きました。

## 使ってみると

**ボタンひとつで AI を呼べます。** 「Claude に考えてもらう」を押すと、開いてあるチャットが動き出し、言葉を書いて絵を描きます。ボタンには、つないだ AI の名前が出ます。設定の「Claude に調整してもらう」では、絵を見て、つまみを二つか三つ動かし、理由も伝えます。Claude Code と Codex は、チャットで一度机を使えば、あとは自分から応えます。Windows の Claude Code 2.1.263 と Codex 0.180.0 で試しました。ほかのソフトでは、チャットに一行入るので、送信は自分で押します。AI が手元にないときは、頼みごと全体をコピーして、どのチャットにも貼れます。

**決めた数字は、どこでも同じです。** たとえば CFG は、絵が言葉にどれだけ忠実かを決める数字です。ページで決めて描くと、AI が読む数字も、ComfyUI のノードの数字も同じになります。すでに描いた絵の数字は、チャットで頼むかノードで変えると、もう一方も変わります。

<p><img alt="同じ CFG 2.3 が三か所に。ページの設定で自分で決めた値、チャットでの AI の返事、ComfyUI のノードの中。" src="../../assets/underlight/number-ja.webp" width="100%"></p>

**自分で動かした数字は黄色になります。** AI にもそれが見えていて、変える前にあなたに聞きます。設定の名前を押すと、元に戻ります。

**ComfyUI のワークフローも見られます。** ComfyUI の出力フォルダーにある絵には、どれもワークフローが入っています。絵を ComfyUI にドラッグすると開きます。AI に頼んで開いてもらうこともできます。そこから実行しても、送られる内容はページと同じです。

**描けなかったときは、理由が出ます。** たとえば「描いている途中でビデオメモリがいっぱいになりました。絵を小さくするか、グラフィックボードを使うほかのソフトを閉じてください。」その下のボタンは「1088 × 720 で描き直す」です。

**モデルは、聞いてからダウンロードします。** 先に大きさが出ます。このパソコンの別の ComfyUI にもうあるモデルは、ダウンロードし直しません。同じドライブなら共有するので、場所を余分に取りません。別のドライブにあるときはコピーします。

## パソコンの外に出るもの

絵はあなたのパソコンで描かれ、そこに残ります。AI に書いたことは、いまと同じように、その AI の会社に送られます。AI が机で読んだものや見た絵も送られます。Underlight がネットにつなぐのは、あなたが頼んだファイルを取るとき、ComfyUI の拡張機能に問題がないか調べるとき、初めて印刷用のファイルを書き出すときに、カラープロファイルを一度だけ取るときです。接続先は[一覧（英語）](../../PRIVACY.md#what-underlight-sketchiii-asks-the-network-for)にまとめてあります。

NovelAI を使う機能は、はじめは切ってあります。使うと、書いた言葉が NovelAI に送られ、料金がかかります。Midjourney 用の機能は何も送りません。言葉は自分でコピーします。

## 料金と、絵の使い道

Underlight も ComfyUI も無料で、自分のパソコンで描くのに料金はかかりません。AI の料金はいまのままです。

絵を売ってよいかは、モデルごとに違います。Anima の絵は販売できます。Krea 2 の絵を販売できるのは、年間の売上が 100 万米ドル未満の場合です。試用だけのモデルも少しあります。動画モデルの MiniMax H3 は、米国、EU、英国、韓国では使えません。できた動画も、これらの地域では使えません。条件は、モデルごとに一文で「モデル」の一覧に書いてあります。

## アンインストール

`Install.bat` をもう一度開いて「外す」を押すか、AI に頼みます。`custom_nodes` の中の Underlight のフォルダーは、`.disabled` で終わる名前に変わります。ComfyUI はもう読み込まないので、削除してもかまいません。AI ソフトに加えた設定も消えます。絵、モデル、一緒に入れた ComfyUI は残ります。それも消すときは、AI に「Underlight を全部消して」と伝えます。先に小さなウィンドウが確認し、「はい」を押すと、絵を「ピクチャ」にコピーして、残りをごみ箱に入れます。AI を使わないときは、ComfyUI を閉じ、残したい絵を別の場所に移してから、最初に選んだフォルダーを削除してください。

<p><img alt="狐の耳の女の子が、通りに渡した紐に R、A、I、N の文字を洗濯物のように干しています。" src="../../assets/underlight/rain.webp" width="100%"></p>

## ComfyUI を使っている方へ

全部を入れずに、欲しいものだけを加えられます。zip を展開し、`underlight` フォルダーでターミナルを開いて、いまの ComfyUI の Python でこの一行を実行します。文字入れの機能が入ります。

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
| `cards` | 「画像生成」と「ラフ」。ワークフローのファイルとして人に渡せます |
| `skills` | 画像モデル向けの書き方をまとめた、AI 用の説明書だけ |

ComfyUI を起動し直すと、`http://127.0.0.1:8188/underlight/` で開きます。どれも約 18 MB で、ページと「画像生成」が付いてきます。`skills` は約 150 KB の文章だけなので、起動し直す必要はありません。

**学習には、いま使っている学習ツールを使います。** sd-scripts では、RTX 5080 を使って、40 枚の絵から 23 分で Anima の画風を最後まで学習しました。musubi-tuner では、40 枚の絵で Krea 2 も最後まで学習しました。kohya_ss、ai-toolkit、OneTrainer、DiffSynth-Studio、Fizgig は 30～80 ステップだけ試しました。SimpleTuner、diffusion-pipe は、つながりますがまだ動かしていません。ZenTrainer は Underlight からは起動できませんが、ZenTrainer で仕上げた画風は読み込んで使えます。

全体の仕組みは [ARCHITECTURE](../../underlight/ARCHITECTURE.md)（英語）にあります。

## もとになっているツール集

Sketchiii は、このリポジトリのツール集 [Agent GenOps](../../README.md)（英語）を手軽に使うための入口です。新しい技術は、まずツール集に入ります。複数のマシンでエージェントを動かす方法、ComfyUI やプロンプト、画像チェックのスキル、LoRA 学習の全工程、ワークフローのコンパイラーなどです。Sketchiii は、その一部を選んで簡単に使えるようにしました。

ツール集の代わりになるものではありません。ComfyUI の画面で作業する方や、ComfyUI の管理をエージェントに任せたい方には、ツール集が向いています。管理もインストールも別々で、片方だけでも使えます。机は必要なコードを自分で持っているため、ツール集の新しい機能は、机のその後の版で使えるようになります。

## 参加とライセンス

不具合の報告も変更の提案も歓迎します。手順は [CONTRIBUTING](../../.github/CONTRIBUTING.md)、セキュリティの問題は [SECURITY](../../.github/SECURITY.md)、リポジトリに入れてはいけないものは [PRIVACY](../../PRIVACY.md) にあります（どれも英語）。

ライセンスは [Apache-2.0](../../LICENSE) です。付属のツールなどに例外があり、[visual-2afc-eye](../../prompt-qa/visual-2afc-eye/LICENSE) は MIT、[rdbg](../../lab/rdbg/) は [Apache-2.0](../../lab/rdbg/LICENSE-APACHE) か [MIT](../../lab/rdbg/LICENSE-MIT) を選べます。Underlight の書体と一部のコードは[別のライセンス](../../underlight/NOTICE)です。cwc がワークフローから作ったファイルは、[そのワークフローの作者のもの](../../underlight/canvas/cwc/LICENSE-OUTPUTS.md)です。
