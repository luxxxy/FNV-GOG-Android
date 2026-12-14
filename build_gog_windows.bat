@echo off
setlocal
rem Build the official Fallout Android 0.10.3 runtime with generated GOG modules.
rem The GOG module table and registry source are staged by the CI workflow.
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
  echo ERROR: official 0.10.3 Fallout Android build script is missing.
  exit /b 1
)
for %%F in (exe_table.c d3dx9_table.c bink_table.c vorbis_table.c vorbisf_table.c galaxy_table.c galaxywrp_table.c) do (
  if not exist "%PORT_DIR%\gen\%%F" (
    echo ERROR: generated native module %%F is missing.
    exit /b 1
  )
)
set "GENGAME="
if not exist "%PORT_DIR%\gen\GAME" (
  echo ERROR: native output marker is missing.
  exit /b 1
)
set /p GENGAME=<"%PORT_DIR%\gen\GAME"
if /i not "%GENGAME%"=="falloutnv" (
  echo ERROR: generated native code is for "%GENGAME%", not Fallout New Vegas.
  exit /b 1
)
call "%PORT_DIR%\build_windows_falloutnv.bat" "%GAME_DIR%"
exit /b %errorlevel%
