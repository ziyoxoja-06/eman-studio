@echo off
cd /d "%~dp0"
if not exist license_hashes.py (
  echo XATO: license_hashes.py topilmadi.
  echo Eman Kalit da "Kodlarni AutoSync'ga yozish" ni bosing va shu papkani ^(eman_studio^) tanlang.
  pause
  exit /b 1
)
python -m pip install -q requests beautifulsoup4 customtkinter websocket-client tkcalendar pyinstaller
for %%t in (test_f1 test_history test_f2 test_f3 test_f4 test_i18n) do (
  python tests\%%t.py || (echo TESTLAR O'TMADI: %%t & pause & exit /b 1)
)
python -m PyInstaller --noconfirm --onefile --windowed --name EmanStudio --version-file version_info.txt --hidden-import license_hashes --hidden-import babel.numbers --collect-data customtkinter --collect-data babel main.py
echo.
echo Tayyor: dist\EmanStudio.exe
pause
