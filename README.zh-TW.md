<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <b>繁體中文</b> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<p><img src="assets/underlight/front-zh-Hant.jpg" width="100%" alt="狐耳女孩坐在深色水邊一顆大如岩石的紅毛線球上吃麵。頭頂吊著一張發光的大紙，從背面透出一幅畫：一家人在補一隻像山那麼大的襪子，旁邊是畫它用的參數。一張黃紙條朝她飄下來，寫著「還有另一隻。」"></p>

# Underlight Sketchiii

**ComfyUI，就放在你常用的 AI 旁邊。**

你說一句話，你的 AI 接著想像，寫成繪圖模型讀得懂的英文，再由你自己的顯示卡畫出來。差一點點的時候，你就自己動手：轉一下參數、挪一挪燈，或把不對的地方圈起來。

這裡面沒有內建 AI 助理。平常用哪個，就帶哪個來。你們聊天，畫就擺在旁邊。

<!-- FILM: put the address here -->
<p><a href="assets/underlight/film-zh-Hant.webp"><img src="assets/underlight/film-zh-Hant.webp" width="100%" alt="播放影片：一張圖，從第一句話到印成海報。"></a></p>

<p><img src="assets/underlight/beside-zh-Hant.webp" width="100%" alt="左邊是和 AI 的對話。右邊是畫桌：剛才聊出來的那張圖、AI 寫給模型看的英文，還有可以調的參數。"></p>

## 桌上有什麼

<p>
  <img src="assets/underlight/envelope-draw-zh-Hant.webp" width="820" alt="畫圖：黃紙條上寫著一句話，一家人在補一隻像山那麼大的襪子；旁邊是照這句話畫出來的圖。">
  <img src="assets/underlight/envelope-lines-zh-Hant.webp" width="410" alt="線稿：畫裡的襪子，和同一張圖的黑白線稿。">
  <img src="assets/underlight/envelope-colour-zh-Hant.webp" width="410" alt="上色：線稿，和每一塊都鋪上平整顏色的同一張圖。">
  <img src="assets/underlight/envelope-change-zh-Hant.webp" width="410" alt="改圖：黃圈圈住畫裡的一處，旁邊那張只有那樣東西變了。">
  <img src="assets/underlight/envelope-motion-zh-Hant.webp" width="410" alt="動起來：靜止的圖，和起了風的同一張圖。">
  <img src="assets/underlight/envelope-3d-zh-Hant.webp" width="410" alt="3D：畫裡的襪子，和轉了一點角度的襪子立體模型。">
  <img src="assets/underlight/envelope-use-zh-Hant.webp" width="410" alt="拿去用：原本的圖，和加上標題、日期之後的海報。">
</p>

- **畫圖**：寫一句，畫一張。還沒有想法，就「先看 32 張」小圖，挑一張畫大。
- **線稿**：照片、草圖、畫好的圖，都能變成黑白線稿。
- **上色**：每一塊先鋪上平整的顏色，點哪塊就換哪塊。
- **改圖**：圈一處，說想變成什麼。你指的那樣東西會變，其餘照舊。手和窗外的景它改不好。
- **動起來**：讓雨、風、頭髮動起來，做成幾秒的短片。
- **3D**：把畫裡的東西變成可以轉著看的模型。背面畫裡看不到，是猜的。
- **拿去用**：加標題、放大、拆成圖層，或準備印刷檔。

也可以拿自己的圖，教模型學會你的畫風。

## 開始

1. [下載 zip 壓縮檔](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)，全部解壓縮。
2. 打開裡面的 `underlight\setup\windows` 資料夾，按兩下 `Install.bat`（有些電腦只顯示 Install）。Windows 不認得這個檔案，會先問你一聲。
3. 選一個新資料夾，或你已經有的 ComfyUI（0.46 以上）。

畫桌會在瀏覽器裡開啟，看看你的顯示卡，推薦一個跑得動的模型。

ComfyUI 加上最小的一套模型，一共要下載 7.7 GB。每秒 10 MB 大約一刻鐘，每秒 2 MB 大約一小時，其餘的事約五分鐘。

也可以把這句話交給能在你電腦上執行指令的 AI：

> 幫我在這台電腦上裝好 Underlight Sketchiii，照這份說明做：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**連上你的 AI。** Claude、Codex、Cursor、Gemini CLI、Trae 等程式，畫桌可以替你接好；其他程式，它會寫好幾行設定讓你貼進去。只能在網頁上聊天的 AI 也行：把畫桌寫好的那段話複製給它，再把回答貼回來。

介面有繁體中文、简体中文、English、日本語、한국어。

## 需要什麼

<p>
  <img src="assets/underlight/lion.webp" width="270" alt="獅子坐在理髮椅上，讓人吹乾鬃毛。">
  <img src="assets/underlight/hen.webp" width="270" alt="燈籠照亮的穀倉裡，一隻母雞的影子是暴龍，狐狸正要溜走。">
  <img src="assets/underlight/snowman.webp" width="270" alt="雪人用手替蠟燭擋雨，自己正在融化。">
</p>

- **系統**：64 位元的 Windows 11。
- **顯示卡**：NVIDIA，RTX 20 系列或更新，顯示記憶體 8 GB 以上。3D 只在 16 GB 的卡上試過。
- **記憶體**：16 GB 以上，較大的模型要 24 或 32 GB。
- **硬碟**：安裝 ComfyUI 時要空出 15 GB，裝好後佔 4.6 GB。模型另計，最小的一套 Anima Turbo 是 5.6 GB。

在 RTX 5080 上實測：

| | |
|---|---|
| 從第二張圖起，每張 | Anima Turbo 約 2 秒，MOSS-Image Turbo 1.1 約 3 秒，Krea 2 Turbo 約 5 秒 |
| 圈一處改 | 約 4 秒 |
| 三段三秒的短片 | 一共 2 分 40 秒，含載入模型 |
| 一個 3D 模型 | 一分鐘出頭 |
| 用 40 張圖學一種畫風 | 23 分鐘 |

把這張卡的顯示記憶體限制在 8 GB，「新的一張」和「圈一處改」也跑得完。真正的 8 GB 顯示卡、Windows 10、Mac、AMD 顯示卡和 Linux 都還沒試過。

## 用了會發現的五件事

**黃色的是你的。** 你轉過的參數會變成黃色。你沒點頭，你的 AI 就動不了它；按「交給 AI」，它才能再調。

**一個數字，三個地方。** CFG 可以在網頁上轉、在聊天裡說，也可以在 ComfyUI 的節點裡填。三邊都是同一個數字。

<p><img src="assets/underlight/number-zh-Hant.webp" width="100%" alt="同一個 CFG 2.3 出現三次：網頁上是黃色的，聊天裡由 AI 說出來，ComfyUI 的節點裡也是它。"></p>

**畫的背後就是 ComfyUI 工作流程。** 按「看節點」就會打開，從那裡畫，送出的工作和網頁上一樣。想給別人，就「存成工作流程」，檔案裡寫著需要哪些節點和模型。

**畫不下去，它會說原因。** 例如：「載入模型時顯示記憶體滿了。關掉其他使用顯示卡的程式會有幫助。」下面就有按鈕：「騰空顯示記憶體再畫一次」。

<p><img src="assets/underlight/stopped-zh-Hant.webp" width="820" alt="網頁上的訊息說載入模型時顯示記憶體滿了，下面的按鈕寫著「騰空顯示記憶體再畫一次」。"></p>

**下載之前先問你。** 它會寫明模型有多大，等你按下去。這台電腦上別的 ComfyUI 已經有的模型，不會再下載一次。

## 什麼會離開你的電腦

圖在你的電腦上畫，也留在你的電腦上。你對 AI 說的話會傳到它的公司，和現在一樣；AI 看過的圖也會。畫桌自己只為兩件事上網：下載你同意的東西，還有查詢節點套件。

NovelAI 是例外，平常關著。你打開它以後，你寫的話會傳到 NovelAI，由它畫圖並收費。

## 要花多少錢

畫桌和 ComfyUI 都免費，在自己的電腦上畫多少張都不收費。你的 AI 照原本的方式計費。

每個模型有自己的授權條款，有些不能商用，例如 Qwen-Image 2.1。要拿圖去賺錢，先看所用模型的條款。

## 不想用了

再開一次 `Install.bat`，按「移出來」，或請你的 AI 代勞。Underlight 的資料夾會移到旁邊，加在 AI 程式裡的設定也會拿掉。圖和模型都會留著。

## 只拿一樣

<p><img src="assets/underlight/rain.webp" width="100%" alt="狐耳女孩把 R、A、I、N 四個字母晾在橫過街道的繩子上。"></p>

已經有自己的 ComfyUI，只想要其中一樣？在解壓縮後的 `underlight` 資料夾裡，用執行 ComfyUI 的那個 Python 跑這一行，路徑換成你的：

```
python cli.py take poster --into "E:\ComfyUI_windows_portable"
```

想要別的，就把 `poster` 換成表裡的名字：

| 名字 | 拿到什麼 | 大小 |
|---|---|---|
| `poster` | 替圖加上標題、時間、地點，用真正的字型排 | 16 MB |
| `circle` | 圈一處改 | 16 MB |
| `doctor` | 檢查 ComfyUI 哪裡壞了，能修的就修 | 15 MB |
| `light` | 一盞燈，照在圖上 | 16 MB |
| `training` | 訓練自己的畫風 | 17 MB |
| `cards` | 畫新圖、先看 32 張小圖再挑，也能存成工作流程 | 15 MB |
| `skills` | 只有給 AI 讀的說明：怎麼替繪圖模型寫提示詞 | 120 KB |

除了 `skills`，其他都附有網頁。重新啟動 ComfyUI，再打開 `http://127.0.0.1:8188/underlight/`。之後再拿別的，會和先前的合在一起。

`training` 可以接著用你現有的訓練器。sd-scripts 完整訓練過一次；kohya_ss、musubi-tuner、ai-toolkit、OneTrainer、DiffSynth-Studio 和 Fizgig 各試了 30 到 80 步；SimpleTuner、diffusion-pipe 和 ZenTrainer 已接上，還沒跑過。

<p><img src="assets/underlight/noodles.webp" width="100%" alt="夜裡的穀倉，狐耳女孩坐在木桶上吃麵，黃紙條像雨一樣落在她身上。"></p>

## 用 agent 管理繪圖模型

這個儲存庫還有一套工具箱，讓程式開發 agent 替你照顧本機或伺服器上的 ComfyUI，並附一本實戰手冊。說明有[英文](README.md#for-people-who-run-image-models-with-agents)和[簡體中文](README.zh-CN.md)。

## 貢獻與授權

歡迎一起改進，準備工作寫在 [CONTRIBUTING](.github/CONTRIBUTING.md)。安全問題請照 [SECURITY](.github/SECURITY.md) 回報。想知道它怎麼搭起來的，看 [underlight/](underlight/)。

本專案採用 [Apache-2.0](LICENSE)，兩個例外：[visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE) 是 MIT；[rdbg](lab/rdbg/) 可在 [Apache-2.0](lab/rdbg/LICENSE-APACHE) 和 [MIT](lab/rdbg/LICENSE-MIT) 之間任選。cwc 從工作流程產生的檔案，屬於[該工作流程的作者](underlight/canvas/cwc/LICENSE-OUTPUTS.md)。
