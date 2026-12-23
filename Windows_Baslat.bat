@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0Uygulama" || goto error
for %%V in (3.12 3.13 3.11) do (
  py -%%V -c "import struct,sys; sys.exit(struct.calcsize('P') != 8)" >nul 2>&1
  if not errorlevel 1 (
    py -%%V start.py
    goto done
  )
)
python -c "import sys,struct; sys.exit(not (sys.version_info[:2] in [(3,11),(3,12),(3,13)] and struct.calcsize('P') == 8))" >nul 2>&1
if errorlevel 1 goto error
python start.py
:done
if errorlevel 1 pause
exit /b
:error
echo ZIP'i tamamen cikarin. Windows icin Python 3.12 64-bit kurun.
echo Python kurulumunu kontrol edin ve tekrar deneyin.
pause
exit /b 1
