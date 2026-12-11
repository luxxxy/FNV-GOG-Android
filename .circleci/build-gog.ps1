$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$ProgressPreference = "SilentlyContinue"
$repo = (Get-Location).Path

# Persist the complete build output so failures can be diagnosed without copying CircleCI logs.
$transcriptPath = Join-Path $repo "circleci-build-diagnostic.log"
Start-Transcript -Path $transcriptPath -Force | Out-Null
trap {
    $record = $_
    # Stop-Transcript releases its exclusive file handle before we append the error details.
    try { Stop-Transcript | Out-Null } catch {}
    try {
        "`n===== TERMINATING ERROR =====" | Add-Content -LiteralPath $transcriptPath
        ($record | Format-List * -Force | Out-String) | Add-Content -LiteralPath $transcriptPath
    } catch {
        Write-Host ("Could not append terminating error to transcript: " + $_)
    }
    throw $record
}

Write-Host "=== CircleCI GOG build preflight ==="
Write-Host ("Working directory: " + $repo)
Write-Host ("PowerShell: " + $PSVersionTable.PSVersion)
Write-Host ("Java command: " + ((Get-Command java -ErrorAction SilentlyContinue).Source))
Write-Host ("Python command: " + ((Get-Command python -ErrorAction SilentlyContinue).Source))
try { & java -version 2>&1 | Out-Host } catch { Write-Host ("Java version check failed: " + $_) }
try { & python --version 2>&1 | Out-Host } catch { Write-Host ("Python version check failed: " + $_) }
$game = Join-Path $repo "game"
New-Item -ItemType Directory -Force $game | Out-Null

# GitHub token is required only to read the private repository's own GOG release assets.
if ([string]::IsNullOrWhiteSpace($env:GITHUB_TOKEN)) {
    throw "Add GITHUB_TOKEN in CircleCI Project Settings > Environment Variables. It needs read access to repository contents and release assets."
}
$tag = if ($env:RELEASE_TAG) { $env:RELEASE_TAG } else { "gog-build-1" }
$headers = @{ Authorization = "Bearer $env:GITHUB_TOKEN"; Accept = "application/vnd.github+json"; "X-GitHub-Api-Version" = "2022-11-28"; "User-Agent" = "FNV-GOG-CircleCI" }
$release = Invoke-RestMethod -Headers $headers -Uri "https://api.github.com/repos/luxxxy/FNV-GOG-Android/releases/tags/$tag"
foreach ($name in @("FalloutNV.exe", "binkw32.dll", "libvorbis.dll", "libvorbisfile.dll")) {
    $asset = $release.assets | Where-Object name -eq $name | Select-Object -First 1
    if (-not $asset) { throw "Missing release asset $name in tag $tag" }
    $h = @{ Authorization = "Bearer $env:GITHUB_TOKEN"; Accept = "application/octet-stream"; "X-GitHub-Api-Version" = "2022-11-28"; "User-Agent" = "FNV-GOG-CircleCI" }
    Invoke-WebRequest -Headers $h -Uri $asset.url -OutFile (Join-Path $game $name)
}
Write-Host "Downloaded the four GOG build inputs."

# Install the tools needed by the Windows build host.
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    choco install python --version=3.12.10 -y --no-progress
    if ($LASTEXITCODE -ne 0) { throw "Python installation failed." }
    $env:PATH = "C:\Program Files\Python312;C:\Program Files\Python312\Scripts;$env:PATH"
}
# The upstream Windows build script installs its own portable JDK 17 into port/.jdk.
python -m pip install --upgrade pip
python -m pip install "capstone==5.0.9" "pefile==2024.8.26" cryptography
if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }

# Extract the verified x86 DirectX runtime DLL from Microsoft's June 2010 package.
$dxExe = Join-Path $env:TEMP "directx_Jun2010_redist.exe"
$dxDir = Join-Path $env:TEMP "directx_jun2010"
$extractDir = Join-Path $env:TEMP "directx_x86"
Invoke-WebRequest -Uri "https://download.microsoft.com/download/8/4/a/84a35bf1-dafe-4ae8-82af-ad2ae20b6b14/directx_Jun2010_redist.exe" -OutFile $dxExe
$actual = (Get-FileHash -LiteralPath $dxExe -Algorithm SHA1).Hash.ToLower()
if ($actual -ne "7e5d2e5e1a13fbc47f990cc55cbdb428cd12f759") { throw "DirectX redistributable SHA-1 mismatch: $actual" }
$sevenZip = Join-Path $env:ProgramFiles "7-Zip\7z.exe"
if (-not (Test-Path $sevenZip)) {
    choco install 7zip -y --no-progress
    if ($LASTEXITCODE -ne 0) { throw "7-Zip installation failed." }
}
New-Item -ItemType Directory -Force $dxDir, $extractDir | Out-Null
& $sevenZip x $dxExe "-o$dxDir" -y | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Could not extract DirectX redistributable." }
$cab = Get-ChildItem -Path $dxDir -Filter "JUN2008_d3dx9_38_x86.cab" -Recurse | Select-Object -First 1
if (-not $cab) { throw "DirectX x86 CAB not found." }
& expand.exe $cab.FullName "-F:d3dx9_38.dll" $extractDir | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Could not extract d3dx9_38.dll." }
$dll = Get-ChildItem -Path $extractDir -Filter "d3dx9_38.dll" -Recurse | Select-Object -First 1
if (-not $dll) { throw "d3dx9_38.dll not found." }
Copy-Item $dll.FullName (Join-Path $game "d3dx9_38.dll") -Force

# Install Android SDK 34, Build Tools 34, CMake 3.22.1 and the pinned NDK.
$sdkRoot = Join-Path $env:USERPROFILE "android-sdk"
$env:ANDROID_HOME = $sdkRoot
$env:ANDROID_SDK_ROOT = $sdkRoot
$cmdZip = Join-Path $env:TEMP "android-commandlinetools.zip"
$cmdTemp = Join-Path $env:TEMP "android-commandlinetools"
Invoke-WebRequest -Uri "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip" -OutFile $cmdZip
if (Test-Path $cmdTemp) { Remove-Item $cmdTemp -Recurse -Force }
Expand-Archive -Path $cmdZip -DestinationPath $cmdTemp -Force
$latest = Join-Path $sdkRoot "cmdline-tools/latest"
New-Item -ItemType Directory -Force $latest | Out-Null
Copy-Item (Join-Path $cmdTemp "cmdline-tools/*") $latest -Recurse -Force
$sdkmanager = Join-Path $latest "bin/sdkmanager.bat"
$env:PATH = "$(Join-Path $latest 'bin');$(Join-Path $sdkRoot 'platform-tools');$env:PATH"
$yes = (1..50 | ForEach-Object { "y" }) -join ([string][char]10)
$yes | & $sdkmanager --licenses
& $sdkmanager "platform-tools" "platforms;android-34" "build-tools;34.0.0" "cmake;3.22.1" "ndk;29.0.14206865"
if ($LASTEXITCODE -ne 0) { throw "Android SDK installation failed." }

# Apply the GOG-specific source adaptations and diagnostics used by the current build.
python tools/prepare_circleci_build.py
if ($LASTEXITCODE -ne 0) { throw "GOG source preparation failed." }
python tools/patch_gog_vcall_diagnostic.py
if ($LASTEXITCODE -ne 0) { throw "Vtable diagnostic patch failed." }
python tools/patch_gog_dsound_diagnostics.py
if ($LASTEXITCODE -ne 0) { throw "DirectSound diagnostic patch failed." }

# Build the APK from the user's GOG executable.
$env:FNV_EXTRA_ROOTS = "0x00FDE590"
$env:ANDROID_HOME = $sdkRoot
$env:ANDROID_SDK_ROOT = $sdkRoot
$batch = Join-Path $repo "build_gog_windows.bat"
$command = 'call "' + $batch + '" "' + $game + '"'
cmd.exe /c $command
if ($LASTEXITCODE -ne 0) { throw "GOG Android build failed with exit code $LASTEXITCODE." }
$apk = Join-Path $repo "port/Fallout-debug.apk"
if (-not (Test-Path $apk)) { throw "Build completed without port/Fallout-debug.apk." }
Write-Host "APK ready: $apk"
Stop-Transcript | Out-Null
