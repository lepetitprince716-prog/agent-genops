@echo off
setlocal
set "HERE=%~dp0"
set "RUN=%HERE%underlight-sketchiii\setup\windows\install.ps1"
if not exist "%RUN%" set "RUN=%HERE%install.ps1"
if exist "%RUN%" (
  start "Underlight Sketchiii" /min powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%RUN%"
  exit /b
)
for /f "tokens=2 delims=:" %%c in ('chcp') do set "PAGE=%%c"
chcp 65001 >nul
echo.
echo   Install needs the other files of the zip. Right-click the zip, choose "Extract All", then open Install in the new folder.
echo.
echo   Install 需要压缩包里的其他文件。右键点压缩包，选“全部解压缩”，再打开新文件夹里的 Install。
echo.
echo   Install 需要壓縮檔裡的其他檔案。在壓縮檔上按右鍵，選「解壓縮全部」，再開啟新資料夾裡的 Install。
echo.
echo   Install には zip の中のほかのファイルが必要です。zip を右クリックして「すべて展開」を選び、新しいフォルダーの Install を開いてください。
echo.
echo   Install에는 zip 안의 다른 파일이 필요합니다. zip을 마우스 오른쪽 버튼으로 눌러 '압축 풀기'를 고른 뒤, 새 폴더의 Install을 여세요.
echo.
pause
chcp %PAGE% >nul
