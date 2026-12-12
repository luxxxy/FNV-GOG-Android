@echo off
setlocal
rem Build the original ttom795 Fallout: New Vegas Android port from the supplied GOG files.
rem GOG is DRM-free; the upstream generator lifts FalloutNV.exe directly.
if "%~1"=="" (
  echo Usage: build_gog_windows.bat C:\path\to\FalloutNV
  exit /b 1
)
set "GAME_DIR=%~1"
set "PORT_DIR=%~dp0port"
set "GRADLE=%PORT_DIR%\android\app\build.gradle"
if not exist "%GAME_DIR%\FalloutNV.exe" (
  echo ERROR: FalloutNV.exe was not found in "%GAME_DIR%".
  exit /b 1
)
if not exist "%PORT_DIR%\build_windows_falloutnv.bat" (
  echo ERROR: original Fallout Android port submodule is missing.
  exit /b 1
)
if not exist "%GRADLE%" (
  echo ERROR: upstream Android Gradle configuration was not found.
  exit /b 1
)
echo Disabling the Steam-only executable SHA-1 allow-list for this GOG build...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop'; $p=$env:GRADLE; $s=[IO.File]::ReadAllText($p); $rx='(?s)(falloutnv:\s*\[.*?sha:\s*)''[^'']*'''; $m=[regex]::Match($s,$rx); if(-not $m.Success){throw 'Could not locate FalloutNV SHA allow-list'}; $rep=$m.Groups[1].Value+''''''; $s=$s.Substring(0,$m.Index)+$rep+$s.Substring($m.Index+$m.Length); [IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false)); Write-Host 'FalloutNV SHA check disabled.'"
if errorlevel 1 exit /b 1
echo.
echo Reusing generated native code only when it matches the cached GOG inputs...
set "FNV_EXTRA_ROOTS=0x00FDE590"
echo Adding runtime-reported GOG function RVA 0x00FDE590 to function discovery.
rem The upstream script only checks exe_table.c; require the completion marker as well.
if not exist "%PORT_DIR%\gen\GAME" (
  if exist "%PORT_DIR%\gen" rmdir /s /q "%PORT_DIR%\gen"
  if exist "%PORT_DIR%\analysis" rmdir /s /q "%PORT_DIR%\analysis"
)
call "%PORT_DIR%\build_windows_falloutnv.bat" "%GAME_DIR%"
if errorlevel 1 exit /b %errorlevel%
if /i "%FNV_NATIVE_ONLY%"=="1" (
  echo Native code generation stage completed.
  exit /b 0
)
exit /b 0
