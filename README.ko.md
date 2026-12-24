<p align="right"><sub><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.zh-TW.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <b>한국어</b></sub></p>

<img src="assets/underlight/front-ko.jpg" width="100%" alt="여우 귀를 단 소녀가 어두운 물가에서 바위만 한 붉은 털실 뭉치에 앉아 국수를 먹고 있어요. 머리 위에는 빛나는 천이 걸려 있고, 온 가족이 산만큼 커다란 양말을 깁는 그림과 그 그림을 그린 설정이 비쳐 보여요. 노란 쪽지 한 장이 소녀 쪽으로 떨어져요. 나머지 한 짝도.">

# Underlight Sketchiii

**늘 쓰는 AI 바로 옆에, ComfyUI.**

한 줄만 말하세요. 나머지는 AI가 상상해서 이미지 모델이 잘 알아듣는 영어 프롬프트로 써 줘요. 그림은 내 그래픽카드가 그려요. 거의 다 됐는데 조금 아쉬울 때는 직접 손을 대요. 눈금을 밀고, 램프를 옮기고, 마음에 안 드는 곳에 동그라미를 치면 돼요.

AI는 들어 있지 않아요. 지금 쓰는 AI를 그대로 데려오세요. 대화하는 동안 그림이 바로 옆에 놓여 있어요.

<!-- FILM: put the address here -->
<a href="assets/underlight/film-ko.webp"><img src="assets/underlight/film-ko.webp" width="100%" alt="영상 보기: 첫 한마디에서 인쇄한 포스터까지, 그림 한 장이 완성되는 3~4분."></a>

<img src="assets/underlight/beside-ko.webp" width="100%" alt="왼쪽은 AI와 나눈 대화예요. 오른쪽은 그 대화로 그린 그림, AI가 모델에게 쓴 프롬프트, 설정이 있는 페이지예요.">

## 할 수 있는 것

<p>
  <img src="assets/underlight/envelope-draw-ko.webp" width="820" alt="그리기. 온 가족이 산만큼 커다란 양말을 깁고 있다는 노란 한 줄과, 그 한 줄로 그린 그림.">
  <img src="assets/underlight/envelope-lines-ko.webp" width="410" alt="선화. 채색된 양말 그림과, 같은 그림을 검은 선으로 바꾼 것.">
  <img src="assets/underlight/envelope-colour-ko.webp" width="410" alt="채색. 선화와, 칸마다 밑색을 깐 같은 그림.">
  <img src="assets/underlight/envelope-change-ko.webp" width="410" alt="고치기. 한 곳에 노란 동그라미를 친 그림과, 그것만 바뀐 그림.">
  <img src="assets/underlight/envelope-motion-ko.webp" width="410" alt="움직임. 멈춰 있는 그림과, 바람이 부는 같은 그림.">
  <img src="assets/underlight/envelope-3d-ko.webp" width="410" alt="3D. 그림 속 양말과, 옆으로 살짝 돌린 양말 3D 모델.">
  <img src="assets/underlight/envelope-use-ko.webp" width="410" alt="활용. 그림과, 거기에 제목과 날짜를 넣어 만든 포스터.">
</p>

- **그리기:** 한 줄 쓰면 그림이 나와요. 작은 그림 32장을 먼저 보고 한 장을 골라도 돼요.
- **선화:** 사진, 스케치, 채색한 그림을 흑백 선화로 바꿔요.
- **채색:** 선화의 칸마다 밑색을 깔아요. 칸을 누르면 그 색만 바꿀 수 있어요.
- **고치기:** 한 곳에 동그라미를 치고 어떻게 바꿀지 말하세요. 나머지는 그대로예요. 서로 다른 요청 51개 중 36개가 한 번에 됐어요. 손과 창밖 풍경은 잘 못 고쳐요.
- **움직임:** 비, 바람, 머리카락, 빛. 그림이 몇 초 동안 움직여요.
- **3D:** 그림 속 물건을 돌려 보고 3D 프린터로 출력할 수 있는 모델로 만들어요. 안 보이는 뒷면은 짐작해서 채워요.
- **활용:** 진짜 폰트로 제목을 넣고, 크게 키우고, 인쇄용 파일로 저장해요.

## 시작하기

1. [ZIP 파일을 내려받아](https://github.com/lepetitprince716-prog/agent-genops/archive/refs/heads/main.zip) 압축을 모두 풀어요.
2. `underlight\setup\windows` 폴더에서 `Install.bat`을 두 번 눌러요. Windows가 모르는 파일이라며 실행할지 물을 수 있어요.
3. 새 폴더를 고르거나, 이미 쓰는 ComfyUI를 골라요. ComfyUI는 0.46 이상이어야 하고, 0.46에서는 노드에 조절 눈금이 나오지 않아요.

새 폴더에 설치했다면 브라우저에 Underlight 페이지, 곧 ‘책상’이 열려요. 쓰던 ComfyUI에 넣었다면 ComfyUI를 다시 켜고 `http://127.0.0.1:8188/underlight/`로 들어가세요. 책상은 먼저 그래픽카드를 확인하고, 거기서 돌아가는 모델 하나를 용량과 함께 권한 다음 기다려요.

내 컴퓨터에서 명령을 실행할 수 있는 AI가 있다면 이 말만 건네도 돼요.

> 이 컴퓨터에 Underlight Sketchiii를 설치해 줘. 이 안내대로 하면 돼: https://github.com/lepetitprince716-prog/agent-genops/blob/main/underlight/INSTALL.md

**걸리는 시간:** 거의 다 내려받는 시간이에요. ComfyUI가 2.1GB, 가장 작은 모델이 5.6GB라서 초당 10MB면 15분쯤, 2MB면 한 시간쯤 걸려요. 나머지는 5분 정도예요. 설치 창은 중간에 닫아도 되고, 다시 열면 이어서 받아요.

**쓸 수 있는 AI:** Claude, Codex, Cursor, Gemini CLI, Trae 등은 ‘내 AI 연결’을 누르면 연결돼요. MCP를 지원하는 다른 프로그램에는 책상이 써 주는 몇 줄을 붙여 넣으세요. 웹사이트에서 쓰는 AI라면 내 생각을 복사해서 건네고, 받은 답을 책상에 붙여 넣으면 돼요. AI 없이 프롬프트를 직접 써도 그려져요.

화면은 한국어, English, 日本語, 简体中文, 繁體中文으로 볼 수 있어요.

## 필요한 것

- 64비트 Windows 11
- RTX 20 시리즈 이상의 NVIDIA 그래픽카드, VRAM 8GB 이상. 3D는 16GB에서만 해 봤어요.
- 메모리 16GB. 큰 모델은 24GB나 32GB가 필요해요.
- ComfyUI를 설치하는 동안 디스크 여유 공간 15GB. 설치가 끝나면 4.6GB를 쓰고, 가장 작은 모델이 5.6GB를 더 써요.

RTX 5080에서 두 번째 그림부터는 한 장에 Anima Turbo가 약 2초, MOSS-Image Turbo 1.1이 약 3초, Krea 2 Turbo가 약 5초 걸려요. 한 곳 고치기는 약 4초예요. 3초짜리 영상 세 개를 한꺼번에 만드는 데는 모델을 불러오는 시간까지 2분 40초가 걸렸어요.

모두 Windows 11과 RTX 5080 한 장으로 잰 결과예요. ‘새 그림’과 ‘한 곳 고치기’는 이 카드의 VRAM을 8GB로 제한해도 돌아갔지만, 실제 8GB 카드에서는 아직 해 보지 않았어요. Windows 10, AMD 그래픽카드, Mac, Linux, ComfyUI 데스크톱 앱, Stability Matrix에서도 아직 해 보지 않았어요.

<p>
  <img src="assets/underlight/lion.webp" width="270" alt="사자가 이발소 의자에 앉아 갈기를 드라이어로 말리고 있어요.">
  <img src="assets/underlight/hen.webp" width="270" alt="등불을 켠 헛간의 암탉. 그림자는 티라노사우루스이고, 여우가 자리를 피하고 있어요.">
  <img src="assets/underlight/snowman.webp" width="270" alt="눈사람이 두 손으로 촛불을 비에서 가려 주며 녹고 있어요.">
</p>

## 써 보면 알게 되는 다섯 가지

**노란색은 내 것이에요.** 내가 바꾼 값은 노란색이 돼요. AI는 그 값을 바꾸기 전에 나에게 물어봐야 해요. ‘CFG: AI에게 맡기기’를 누르면 다시 AI가 정할 수 있어요.

**값은 하나, 보이는 곳은 셋.** CFG를 페이지에서 바꿔도, 대화로 부탁해도, ComfyUI 노드에 직접 입력해도 세 곳에 같은 숫자가 보여요.

**페이지 뒤에는 실제로 그림을 그리는 워크플로가 있어요.** ‘노드 보기’를 누르면 ComfyUI에서 열려요. 거기서 실행해도 똑같은 작업이 들어가요.

<img src="assets/underlight/number-ko.webp" width="100%" alt="세 곳에 보이는 같은 CFG 2.3. 페이지에서는 노란색으로, 채팅에서는 AI의 답 속에, ComfyUI에서는 노드 안에 있어요.">

**멈추면 이유 한마디와 버튼이 나와요.** “모델을 불러오는 중에 그래픽 메모리가 가득 찼습니다. 그래픽카드를 쓰는 다른 프로그램을 닫으면 도움이 됩니다.” 그 아래에 ‘그래픽 메모리를 비우고 다시 그리기’ 버튼이 있어요.

<img src="assets/underlight/stopped-ko.webp" width="820" alt="그래픽 메모리가 가득 찼다는 안내와, 그 아래의 ‘그래픽 메모리를 비우고 다시 그리기’ 버튼.">

**모델은 물어보고 받아요.** 용량을 먼저 보여 줘요. 이 컴퓨터의 다른 ComfyUI에 이미 있는 모델은 다시 내려받지 않아요. 다른 드라이브에 있으면 복사하기 때문에 그만큼 공간을 써요.

## 내 컴퓨터 밖으로 나가는 것

그림은 내 컴퓨터에서 그리고 내 컴퓨터에 남아요. AI에게 쓴 말은 지금처럼 그 AI 회사로 가고, AI가 들여다본 그림도 함께 가요. 책상은 내가 허락한 파일을 받을 때와 노드 팩을 찾아볼 때 인터넷을 써요.

NovelAI는 직접 켜기 전까지 꺼져 있어요. 켜고 쓰면 프롬프트가 NovelAI로 가고, 그림도 요금도 그쪽에서 처리해요. Midjourney 추가 기능은 아무것도 보내지 않아요. 프롬프트를 직접 복사해서 옮기면 돼요.

## 비용과 라이선스

책상과 ComfyUI는 무료이고, 내 그래픽카드로 그리는 그림에도 돈이 들지 않아요. AI 요금은 지금 내는 그대로예요.

모델 라이선스는 만든 곳마다 달라요. 그린 그림을 팔아도 되는 모델이 많지만, 수입이 일정 금액보다 적어야 하는 모델도 있고 연구·시험용으로만 쓸 수 있는 모델도 있어요. MiniMax H3는 한국에서 쓸 수 없고, 이 모델로 만든 영상도 한국에서 쓸 수 없어요. 조건은 책상의 ‘모델’에 모델마다 한 문장으로 적혀 있어요.

## 지우기

`Install.bat`을 다시 열어 ‘빼기’를 누르거나 AI에게 빼 달라고 하세요. Underlight 폴더를 옆으로 옮기고, AI 프로그램 설정에 넣었던 항목을 빼요. 그림과 모델은 남아요. 함께 설치한 ComfyUI도 처음에 고른 폴더에 그대로 있어요. 그 폴더까지 지우려면 남길 그림과 모델을 먼저 옮겨 두세요.

## 하나만 가져가기

<img src="assets/underlight/rain.webp" width="100%" alt="여우 귀 소녀가 골목을 가로지른 빨랫줄에 R, A, I, N 글자를 널어 말리고 있어요.">

이미 쓰는 ComfyUI에 기능 하나만 넣고 싶다면, ZIP 압축을 풀고 `underlight` 폴더에서 터미널을 여세요. 제목 넣기는 이렇게 가져가요.

```
python cli.py take poster --into "E:\ComfyUI_windows_portable"
```

`python`은 ComfyUI를 실행하는 Python이고, 끝의 경로는 내 ComfyUI 폴더예요. 다른 기능은 `poster` 자리에 아래 이름을 넣으세요.

| 이름 | 가져가는 것 |
|---|---|
| `poster` | 그림에 제목, 시간, 장소를 진짜 폰트로 넣기 |
| `circle` | 동그라미 친 곳만 고치기 |
| `light` | 그림에 램프 비추기 |
| `doctor` | ComfyUI가 왜 안 되는지 찾고, 고칠 수 있는 것은 고치기 |
| `training` | 내 그림으로 화풍 LoRA 학습하기 |
| `cards` | ‘새 그림’과 ‘먼저 32장’. 워크플로 파일로 저장해 나눌 수도 있어요 |
| `skills` | AI가 이미지 프롬프트를 쓰기 전에 읽는 글만 |

ComfyUI를 다시 켜고 `http://127.0.0.1:8188/underlight/`를 여세요. 페이지와 ‘새 그림’이 함께 들어가서 하나에 16MB쯤이에요. `skills`는 글만 120KB이고, 다시 켤 필요도 없어요.

**학습은 이미 쓰는 트레이너로 해요.** RTX 5080에서 sd-scripts로 그림 40장을 끝까지 학습해 Anima 화풍 LoRA를 만드는 데 23분 걸렸어요. kohya_ss, musubi-tuner, ai-toolkit, OneTrainer, DiffSynth-Studio, Fizgig는 30~80스텝만 돌려 봤어요. SimpleTuner, diffusion-pipe, ZenTrainer는 연결만 해 두었고 아직 돌려 보지 않았어요.

<img src="assets/underlight/noodles.webp" width="100%" alt="밤의 헛간, 여우 귀 소녀가 나무통에 앉아 국수를 먹고 노란 쪽지가 비처럼 쏟아져요.">

## 에이전트로 이미지 모델을 운영한다면

이 저장소에는 코딩 에이전트로 ComfyUI와 서버를 관리하는 도구 모음과 안내서도 있어요. [영어 README](README.md#for-people-who-run-image-models-with-agents)에서 볼 수 있어요.

## 기여와 라이선스

기여를 환영해요. 준비 방법은 [CONTRIBUTING](.github/CONTRIBUTING.md), 보안 문제를 알리는 방법은 [SECURITY](.github/SECURITY.md), 저장소에 올리면 안 되는 것은 [PRIVACY](PRIVACY.md)에 있어요(모두 영어).

[Apache-2.0](LICENSE) 라이선스예요. 예외로 [visual-2afc-eye](prompt-qa/visual-2afc-eye/LICENSE)는 MIT이고, [rdbg](lab/rdbg/)는 [Apache-2.0](lab/rdbg/LICENSE-APACHE)과 [MIT](lab/rdbg/LICENSE-MIT) 중에서 고를 수 있어요. cwc가 워크플로로 만든 파일은 [그 워크플로 주인의 것](underlight/canvas/cwc/LICENSE-OUTPUTS.md)이에요.
