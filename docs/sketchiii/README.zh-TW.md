<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <b>繁體中文</b> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a></sub></p>

<p><img src="../../assets/underlight/front-zh-Hant.jpg" width="100%" alt="狐耳女孩坐在深色水邊一顆大如岩石的紅毛線球上吃麵，抬頭看著吊在上方的一張發光的紙。紙上是已經連上 AI 的畫桌：黃紙條寫著「一家人在補一隻像山那麼大的襪子」，按鈕是「讓 Claude 構思」，下面是照這句話畫出來的四張圖。另一張黃紙條朝她飄下來，寫著「還有另一隻。」"></p>

# Underlight Sketchiii

**幫你常用的 AI 添一張畫桌。**

你寫一句話，例如「一家人在補一隻像山那麼大的襪子」。剩下的交給你的 AI 去想：畫哪一刻、光從哪裡來、每個人站在哪裡，再用繪圖模型最容易讀懂的寫法寫成英文。圖畫得好不好，有很大一部分取決於這段文字。你自己的顯示卡照著它一次畫四張，四張要差多遠，由你決定。挑一張接著做，可以告訴 AI，也可以自己動手：拉一下滑桿、挪一挪燈，或把那個地方圈起來。

這些都在「畫桌」上進行。它是瀏覽器裡的一個網頁，就開在聊天視窗旁邊：上面一張紙條用來寫字，下面是你畫過的每一張圖。它本身沒有 AI，要連上你平常用的那個，例如 Claude、Codex 或 Gemini CLI，網頁上有個按鈕可以叫它。背後執行的是免費軟體 ComfyUI。畫桌有五種主題、手作和玻璃兩種風格，能選白天、夜晚或跟隨系統，也可以自己調一套顏色，或鋪上自己的桌布。

<p><img src="../../assets/underlight/envelope-draw-zh-Hant.webp" width="100%" alt="生成：黃紙條上寫著一句話，一家人在補一隻像山那麼大的襪子；旁邊是照這句話畫出來的四張圖：近看、遠看、從襪子裡往外看、夜裡從天上看。"></p>

四張裡的第一張，AI 寫了一大段英文，以下是其中幾句：

> High on a wooden ladder stands the grandmother in a dark green coat and a white bun, tiny before the wall of wool, and pushes a steel needle as long as an oar through a round patch of dark red wool with both hands. […] It is the last hour of the afternoon in winter: a low golden sun shines from the left edge over the snow […]

<p><img src="../../assets/underlight/beside-zh-Hant.webp" width="100%" alt="左邊是和 AI 的對話。右邊是畫桌：上面是寫字的紙條，中間是 AI 剛畫好的四張圖，下面是七類能做的事。"></p>

<!-- FILM: put the address here -->
<p><a href="../../assets/underlight/film-zh-Hant.webp"><img src="../../assets/underlight/film-zh-Hant.webp" width="100%" alt="播放影片：一句話怎麼變成一張圖，一分鐘。"></a><br><sub>影片裡的文字是簡體中文。</sub></p>

## 能做什麼

<p>
  <img src="../../assets/underlight/envelope-lines-zh-Hant.webp" width="49%" alt="線稿：畫裡的襪子，和同一張圖的黑白線稿。">
  <img src="../../assets/underlight/envelope-colour-zh-Hant.webp" width="49%" alt="上色：線稿，和每一塊都鋪上平整顏色的同一張圖。">
  <img src="../../assets/underlight/envelope-change-zh-Hant.webp" width="49%" alt="編輯：黃圈圈住畫裡的一處，旁邊那張只有那樣東西變了。">
  <img src="../../assets/underlight/envelope-motion-zh-Hant.webp" width="49%" alt="影片：靜止的圖，和起了風的同一張圖。">
  <img src="../../assets/underlight/envelope-3d-zh-Hant.webp" width="49%" alt="3D：畫裡的襪子，和轉了一點角度的襪子立體模型。">
  <img src="../../assets/underlight/envelope-use-zh-Hant.webp" width="49%" alt="匯出：原本的圖，和加上標題、時間之後的海報。">
</p>

- **生成**：一句話畫四張，要像一點還是差遠一點，由你決定。還在找感覺時，先出二十張小草圖；找到了，再出 4K，也能直接出手機、電腦和超寬螢幕的桌布。
- **線稿**：照片、草圖、畫好的圖，都能變成黑白線稿。
- **上色**：替線稿的每一塊鋪上平整的顏色，點哪塊就換哪塊。
- **編輯**：圈一處，說想變成什麼，圖的其餘部分照舊。我們試了 51 種不同的改法，每種一次，改對 42 個：換顏色、改臉、加東西、拿掉東西，幾乎都對。還不穩的是手（三次都沒成功）、招牌上的字，還有在空地上添一隻動物，大約一半是完整的。
- **影片**：雨、風、頭髮、燈光，動上幾秒。
- **3D**：把畫裡的東西變成可以轉著看、能拿去列印的模型。背面在畫裡看不到，是猜的。
- **匯出**：加標題、放大，或匯出印刷用的檔案。

海報上的字不是繪圖模型畫的，是用真正的字型排的，時間和地點也一起排好：

<p><img src="../../assets/underlight/posters-zh-Hant.webp" width="100%" alt="並排三張海報。《退潮》：女孩和小狗走在水上的木棧道上。《深夜麵包店》：紅頭髮的女人在向日葵裡大笑。《燈塔守夜人》：穿紅大衣的女人在雨中等電車。"></p>

## 開始

1. [下載 zip 壓縮檔](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip)（30 MB，檔名裡的 agent-genops 是這個儲存庫的名字），全部解壓縮。
2. 打開裡面的 `underlight\setup\windows` 資料夾，按兩下 `Install.bat`。Windows 沒看過這個檔案，會先問一聲，請按「執行」。如果跳出的是藍色視窗，請按「其他資訊」，再按「仍要執行」。
3. 選一個新資料夾，或你已經有的 ComfyUI（0.46 或更新），按「就裝這裡」。

不需要系統管理員權限，也不會動到顯示卡驅動程式。選了新資料夾，裝好後按「開啟畫桌」。裝進已有的 ComfyUI，就重新啟動 ComfyUI，再打開 `http://127.0.0.1:8188/underlight/`。畫桌會先看看你的顯示卡，推薦一個跑得動的模型，寫明多大，然後等你同意。

也可以交給能在你電腦上執行指令的 AI。把這句話給它，動手安裝之前會跳出一個小視窗問你：

> 幫我在這台電腦上裝好 Underlight Sketchiii，照這份說明做：https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**要等多久。** 時間大多花在下載上：ComfyUI 2.1 GB，最小的一套模型 5.6 GB。每秒 10 MB 大約 15 分鐘，每秒 2 MB 大約一小時，其餘的事約五分鐘。安裝視窗中途可以關，下次打開會從斷掉的地方接著下載。

**能接哪些 AI。** 按「連上我的 AI」，Claude、Codex、Cursor、Gemini CLI、opencode、Cline、Zed、VS Code 的 Copilot 等都能替你接好。其他程式如果有 MCP 設定，把畫桌給的幾行複製進去。只在網頁上聊天的 AI 也能用：在這台電腦的瀏覽器裡打開它，按畫桌上的「複製給 AI」，貼進聊天，再把回答貼回來。不用 AI，自己寫提示詞也行。

第一次這樣開始：按畫桌上方的「連上我的 AI」，再按你那個程式旁邊的「連接」，然後把那個程式關掉重開，Claude Code 開一個新的工作階段就行。在畫桌上寫一句話，按「讓 Claude 構思」；第一次要由你在聊天裡送出那行字，聊天裡沒有就貼上。也可以直接跟 AI 說：「在我的 Underlight 畫桌上畫一隻母雞，夜裡，在穀倉裡。」之後按兩下桌面上的 Underlight 捷徑就能打開；裝進已有 ComfyUI 的，啟動 ComfyUI，再打開同一個網址。

介面有繁體中文、简体中文、English、日本語、한국어。

## 需要什麼

- 64 位元的 Windows 11。
- NVIDIA 顯示卡，RTX 20 系列或更新，顯示記憶體 8 GB 以上。型號和顯示記憶體可以在工作管理員的「效能」裡看。3D 只在 16 GB 的卡上試過。
- 電腦的記憶體 16 GB 以上，較大的模型要 24 或 32 GB。
- 硬碟空出 15 GB，夠裝 ComfyUI（裝好後佔 4.6 GB）和最小的一套模型 Anima Turbo（5.6 GB）。其他模型另計：用一句話改圖的 FLUX.2 klein 4B 8.4 GB，MOSS-Image Turbo 13 GB，Krea 2 Turbo 18.6 GB，做短片的 Wan 2.2 要 18 到 38 GB。

在 RTX 5080 上，從第二張起，Anima Turbo 每張約 2 秒，MOSS-Image Turbo 約 3 秒，Krea 2 Turbo 約 5 秒。局部重繪約 4 秒。從還沒載入模型開始算，一張 4K 用 MOSS-Image Turbo 約 18 秒，用 Krea 2 Turbo 約 32 秒。三段三秒的短片一起做，含載入模型一共 2 分 40 秒。

這些都是在 Windows 11 和這一張卡上試的。把它的顯示記憶體限制在 8 GB，「文生圖」和「局部重繪」也跑得完，真正的 8 GB 顯示卡還沒試過。Windows 10、AMD 顯示卡、Mac、Linux、ComfyUI 桌面版和 Stability Matrix 也都還沒試過。

<p>
  <img src="../../assets/underlight/lion.webp" width="32%" alt="獅子坐在理髮椅上，讓人吹乾鬃毛。">
  <img src="../../assets/underlight/hen.webp" width="32%" alt="燈籠照亮的穀倉裡，一隻母雞的影子是暴龍，狐狸正要溜走。">
  <img src="../../assets/underlight/snowman.webp" width="32%" alt="雪人用手替蠟燭擋雨，自己正在融化。">
</p>

三張都是在 RTX 5080 上畫的，用的是 MOSS-Image 和畫桌裡可以選的畫風。

## 用起來是這樣

**按一下，就能叫來你的 AI。** 按「讓 Claude 構思」（按鈕上寫的是你連上的那個 AI 的名字），你開著的那個聊天就會接手，寫好文字，畫出來。設定裡的「讓 Claude 調」會先看圖，動兩三個滑桿，再告訴你為什麼。Claude Code 和 Codex 只要在聊天裡用過一次畫桌，之後就會自己回應；這在 Windows 上用 Claude Code 2.1.263 和 Codex 0.180.0 試過。換成其他程式，網頁會把一句話放進聊天，由你送出。手邊沒有 AI，就把整段請求複製下來，貼到哪個聊天都行。

**你設的數字，從頭到尾都是它。** 例如 CFG，它管的是畫面跟你的話跟得多緊。在網頁上設好再畫，AI 讀到的是這個數字，ComfyUI 的節點裡也是。已經畫好的那張，在聊天裡說一聲，或在節點裡改，另一邊會跟著變。

<p><img src="../../assets/underlight/number-zh-Hant.webp" width="100%" alt="同一個 CFG 2.3 出現三次：在網頁的設定裡親手調的，聊天裡由 AI 說出來的，還有 ComfyUI 節點裡的。"></p>

**你自己調過的數字會變成黃色。** 你的 AI 看得見，想改得先問你。按一下參數的名字，就會恢復原樣。

**ComfyUI 的工作流程也在。** ComfyUI 輸出資料夾裡的每張圖都帶著它，把圖拖進 ComfyUI 就能打開，也可以請 AI 幫你在那邊打開。從那裡畫，送出的是同一個工作。

**畫不下去，它會說原因。** 例如：「畫的時候顯示記憶體滿了。把圖畫小一點，或關掉其他使用顯示卡的程式，會有幫助。」下面的按鈕是「再畫一次，1088 × 720」。

**下載模型之前先問你。** 多大，會先寫給你看。這台電腦上別的 ComfyUI 已經有的模型，不會再下載一次：在同一顆硬碟上的直接共用，不多佔空間；在另一顆硬碟上的，會複製一份過來。

## 什麼會離開你的電腦

圖在你的電腦上畫，也留在你的電腦上。你對 AI 說的話會傳到它的公司，和現在一樣；AI 在畫桌上讀到、看到的也會。畫桌自己只為三件事上網：下載你同意的東西，查詢 ComfyUI 的擴充套件有沒有問題，還有第一次匯出印刷檔時下載一次色彩描述檔。它會連的每個位址都列出來了，有[簡體中文](../../PRIVACY.md#underlight-sketchiii-会向网上要什么)和[英文](../../PRIVACY.md#what-underlight-sketchiii-asks-the-network-for)。

NovelAI 是附加功能，平常關著。你打開它以後，你寫的話會傳到 NovelAI，由它畫圖並收費。Midjourney 附加功能什麼都不傳，文字由你自己複製過去。

## 要花多少錢

畫桌和 ComfyUI 都免費，在自己的電腦上畫多少張都不收費。你的 AI 照原本的方式計費。

模型是各家做的，條款各不相同。用 Anima 畫的圖可以賣；Krea 2 要年營收不到一百萬美元才可以賣；少數模型只能試用；影片模型 MiniMax H3 在美國、歐盟、英國和韓國不能用，做出來的短片也不能在那裡用。每個模型的條款，畫桌的「模型」裡都用一句話寫明。

## 解除安裝

再開一次 `Install.bat`，按「移出來」，或請你的 AI 代勞。畫桌只有一個資料夾，在 `custom_nodes` 裡，會改成以 `.disabled` 結尾的名稱，ComfyUI 不再載入它，你可以刪掉；加在 AI 程式裡的設定也會拿掉。圖、模型和跟畫桌一起裝的 ComfyUI 都會留著。這些也不要的話，就對你的 AI 說「把 Underlight 全部拿掉」。會先跳出一個小視窗問你，按了「是」，它會把圖複製到「圖片」資料夾，其餘的放進資源回收筒。沒有 AI 的話，先關掉 ComfyUI，把想留的圖存好，再刪除當初選的那個資料夾。

<p><img src="../../assets/underlight/rain.webp" width="100%" alt="狐耳女孩把 R、A、I、N 四個字母晾在橫過街道的繩子上。"></p>

## 已經在用 ComfyUI 的話

可以不裝整張畫桌，只拿其中一樣。解壓縮以後，在 `underlight` 資料夾裡打開終端機，用你那個 ComfyUI 的 Python 執行這一行，就能裝上加標題的功能：

```
E:\ComfyUI_windows_portable\python_embeded\python.exe cli.py take poster --into "E:\ComfyUI_windows_portable"
```

兩處路徑都換成你自己的。想要別的，就把 `poster` 換成表裡的名字：

| 名字 | 拿到什麼 |
|---|---|
| `poster` | 替圖加上標題、時間、地點，用真正的字型排 |
| `circle` | 局部重繪 |
| `light` | 一盞燈，照在圖上 |
| `doctor` | 檢查 ComfyUI 哪裡壞了，能修的就修 |
| `training` | 用自己的圖訓練畫風 |
| `cards` | 「文生圖」和「草圖」，也能存成工作流程檔給別人 |
| `skills` | 只有給 AI 讀的說明：怎麼替繪圖模型寫提示詞 |

重新啟動 ComfyUI，再打開 `http://127.0.0.1:8188/underlight/`。每樣約 18 MB，會一併裝上網頁和「文生圖」。`skills` 只有約 150 KB 文字，不用重新啟動。

**訓練用你已經有的訓練器。** 用 sd-scripts，四十張圖在 RTX 5080 上 23 分鐘訓練出一個 Anima 畫風 LoRA；用 musubi-tuner，四十張圖也為 Krea 2 完整訓練過一次。kohya_ss、ai-toolkit、OneTrainer、DiffSynth-Studio 和 Fizgig 只試了 30 到 80 步。SimpleTuner 和 diffusion-pipe 已接上，還沒跑過。ZenTrainer 不能從 Underlight 裡啟動，用它訓練好的畫風可以匯入使用。

各部分怎麼搭在一起，看 [ARCHITECTURE](../../underlight/ARCHITECTURE.md)（英文）。

## 它背後的工具箱

Sketchiii 是前端，後端是這個儲存庫裡的工具箱 Agent GenOps（說明有[英文](../../README.md)和[簡體中文](../../README.zh-CN.md)）。新的技術都先進工具箱：怎麼調度多台機器上的 agent，管理 ComfyUI、寫提示詞、檢查圖片的技能，LoRA 訓練的整套流程，還有工作流程編譯器這類工具。Sketchiii 挑出其中一部分，做得簡單好上手。

它不能取代工具箱：平常就在 ComfyUI 裡做事，或讓 agent 管理 ComfyUI 的人，用工具箱更合適。兩套分開維護、分開安裝，只裝哪一套都能用。畫桌自己帶著要用的那份程式碼，所以工具箱裡的新東西，要等畫桌之後的版本才會有。

## 貢獻與授權

歡迎一起改進，準備工作寫在 [CONTRIBUTING](../../.github/CONTRIBUTING.md)。每次提交和 pull request 都會掃描個人資料和金鑰，見 [PRIVACY](../../PRIVACY.md)。安全問題請照 [SECURITY](../../.github/SECURITY.md) 回報。

本專案採用 [Apache-2.0](../../LICENSE)，儲存庫裡附帶的幾個工具例外：[visual-2afc-eye](../../prompt-qa/visual-2afc-eye/LICENSE) 是 MIT；[rdbg](../../lab/rdbg/) 可在 [Apache-2.0](../../lab/rdbg/LICENSE-APACHE) 和 [MIT](../../lab/rdbg/LICENSE-MIT) 之間任選；Underlight 裡的字型和部分程式碼有[各自的授權](../../underlight/NOTICE)。cwc 從工作流程產生的檔案，屬於[該工作流程的作者](../../underlight/canvas/cwc/LICENSE-OUTPUTS.md)。
