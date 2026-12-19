@echo off
REM YouTube Channel Analyzer by Toro - Windows double-click start
REM Sirf is file par double-click karo. Browser apne aap khul jayega.
title YouTube Channel Analyzer - by Toro
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  py run.py %*
  goto :end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python run.py %*
  goto :end
)
echo.
echo Python nahi mila. Pehle https://www.python.org se Python install karo,
echo install karte time "Add Python to PATH" wala box tick karna.
echo Phir is file par dobara double-click karo.
echo.
pause
exit /b 1

:end
echo.
echo App band ho gaya.
pause
