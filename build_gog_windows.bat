@echo off
setlocal
rem GOG-aware wrapper for ttom795/Fallout_Android.
rem Usage: build_gog_windows.bat C:\path\to\FalloutNV
rem The upstream port recompiles DRM-free executables directly. This wrapper adds
rem this exact GOG executable's SHA-1 to the launcher's allow-list before building.
if "%~1"=="" (
  echo Usage: build_gog_windows.bat C:\path\to\FalloutNV
  exit /b 1
)
set "GAME_DIR=%~1"
set "PORT_DIR=%~dp0port"
set "EXE=%GAME_DIR%\FalloutNV.exe"
set "GRADLE=%PORT_DIR%\android\app\build.gradle"
if not exist "%EXE%" (
  echo ERROR: FalloutNV.exe was not found in "%GAME_DIR%".
  exit /b 1
)
if not exist "%PORT_DIR%\build_windows_falloutnv.bat" (
  echo ERROR: port submodule is missing. Clone this repo with:
  echo   git clone --recurse-submodules https://github.com/luxxxy/FNV-GOG-Android.git
  exit /b 1
)
if not exist "%GRADLE%" (
  echo ERROR: upstream Android Gradle configuration was not found.
  exit /b 1
)
echo Calculating SHA-1 for the supplied GOG executable...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop'; $hash=(Get-FileHash -LiteralPath $env:EXE -Algorithm SHA1).Hash.ToLower(); $p=$env:GRADLE; $s=[IO.File]::ReadAllText($p); $rx='(?s)(falloutnv:\s*\[.*?sha:\s*'')([^'']*)('')'; $m=[regex]::Match($s,$rx); if(-not $m.Success){throw 'Could not locate FalloutNV SHA allow-list in build.gradle'}; $old=$m.Groups[2].Value.Split(','); if($old -notcontains $hash){$new=($old + $hash) -join ','; $s=$s.Substring(0,$m.Groups[1].Index)+$m.Groups[1].Value+$new+$m.Groups[3].Value+$s.Substring($m.Groups[3].Index+$m.Groups[3].Length); [IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))}; Write-Host ('GOG FalloutNV.exe SHA-1: '+$hash)"
if errorlevel 1 exit /b 1
echo.
echo Removing any stale generated code so this APK is rebuilt from the selected GOG executable...
if exist "%PORT_DIR%\\gen" rmdir /s /q "%PORT_DIR%\\gen"
if exist "%PORT_DIR%\\analysis" rmdir /s /q "%PORT_DIR%\\analysis"
echo Starting the upstream Android build. GOG code generation runs from your own game files.
call "%PORT_DIR%\build_windows_falloutnv.bat" "%GAME_DIR%"
exit /b %errorlevel%
