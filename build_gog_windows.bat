@echo off
setlocal
rem Build the original upstream Fallout: New Vegas Android port with the
rem already-generated GOG native modules. This wrapper does not patch Gradle,
rem the launcher, audio code, or any upstream source file.
if "%~1"=="" (
  echo Usage: build_gog_windows.bat C:\path\to\FalloutNV
  exit /b 1
)
set "GAME_DIR=%~1"
set "PORT_DIR=%~dp0port"
if not exist "%GAME_DIR%\FalloutNV.exe" (
  echo ERROR: FalloutNV.exe was not found in "%GAME_DIR%".
  exit /b 1
)
for %%F in (d3dx9_38.dll binkw32.dll libvorbis.dll libvorbisfile.dll Galaxy.dll GalaxyWrp.dll) do (
  if not exist "%GAME_DIR%\%%F" (
    echo ERROR: %%F is missing from "%GAME_DIR%".
    exit /b 1
  )
)
if not exist "%PORT_DIR%\build_windows_falloutnv.bat" (
  echo ERROR: original Fallout Android build script is missing.
  exit /b 1
)
if not exist "%PORT_DIR%\gen\GAME" (
  echo ERROR: GOG native code has not been generated.
  exit /b 1
)
set "GENGAME="
set /p GENGAME=<"%PORT_DIR%\gen\GAME"
if /i not "%GENGAME%"=="falloutnv" (
  echo ERROR: generated native code is for "%GENGAME%", not Fallout New Vegas.
  exit /b 1
)
call "%PORT_DIR%\build_windows_falloutnv.bat" "%GAME_DIR%"
exit /b %errorlevel%
