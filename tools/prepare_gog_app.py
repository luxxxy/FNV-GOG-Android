#!/usr/bin/env python3
"""Apply only the Android app identity and folder-preparation changes for GOG."""

from pathlib import Path
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
PORT = Path("port")


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args],
        text=True,
        encoding="utf-8",
    ).strip()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def write(path: Path, source: str) -> None:
    path.write_text(source, encoding="utf-8", newline="\n")


def verify_original_launcher() -> str:
    actual = git("rev-parse", "HEAD")
    if actual != UPSTREAM_COMMIT:
        raise SystemExit(
            f"Wrong upstream baseline: expected {UPSTREAM_COMMIT}, found {actual}"
        )
    launcher = "android/app/src/main/java/com/tj/oblivion/LauncherActivity.java"
    baseline_blob = git("rev-parse", f"HEAD:{launcher}")
    working_blob = git("hash-object", launcher)
    if baseline_blob != working_blob:
        raise SystemExit("The original upstream LauncherActivity.java was modified.")
    return baseline_blob


def prepare_gradle() -> None:
    path = PORT / "android/app/build.gradle"
    source = read(path)

    source = replace_once(
        source,
        "falloutnv: [pkg: 'com.tj.fallout', app: 'Fallout', title: 'Fallout Recompiled', name: 'Fallout: New Vegas',",
        "falloutnv: [pkg: 'com.tj.fallout.gog', app: 'Fallout GOG', title: 'Fallout Recompiled', name: 'Fallout: New Vegas',",
        "set side-by-side GOG package identity",
    )
    source = replace_once(
        source,
        "                dlls: 'd3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll',",
        "                dlls: 'binkw32.dll,libvorbis.dll,libvorbisfile.dll',",
        "let the GOG folder picker accept the bundled DirectX DLL",
    )
    source = replace_once(
        source,
        "        versionCode 1",
        "        versionCode Integer.parseInt(System.getenv('FNV_VERSION_CODE') ?: '1')",
        "set monotonically increasing APK version code",
    )

    signing_block = (
        "    signingConfigs {\n"
        "        fnvGog {\n"
        "            storeFile file(System.getenv(\"FNV_KEYSTORE_PATH\"))\n"
        "            storePassword System.getenv(\"FNV_KEYSTORE_PASSWORD\")\n"
        "            keyAlias \"fnv-gog\"\n"
        "            keyPassword System.getenv(\"FNV_KEYSTORE_PASSWORD\")\n"
        "        }\n"
        "    }\n\n"
        "    buildTypes {\n"
    )
    source = replace_once(source, "    buildTypes {\n", signing_block, "add stable GOG APK signing")
    old_debug = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    new_debug = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            signingConfig signingConfigs.fnvGog\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    source = replace_once(source, old_debug, new_debug, "sign the installable GOG debug APK")
    write(path, source)


def prepare_runtime_package_path() -> None:
    path = PORT / "runtime/game.h"
    source = read(path)
    source = replace_once(
        source,
        '#define GAME_PKG_DIR   "com.tj.fallout"',
        '#define GAME_PKG_DIR   "com.tj.fallout.gog"',
        "match the runtime package directory to the GOG app id",
    )
    write(path, source)


def prepare_d3dx_staging() -> None:
    path = PORT / "android/app/src/main/java/com/tj/oblivion/OblivionActivity.java"
    source = read(path)

    on_create = (
        "    protected void onCreate(Bundle savedInstanceState) {\n"
        "        saveLastExit();"
    )
    on_create_new = (
        "    protected void onCreate(Bundle savedInstanceState) {\n"
        "        installBundledD3dx();\n"
        "        saveLastExit();"
    )
    source = replace_once(source, on_create, on_create_new, "stage DirectX before SDL startup")

    method_anchor = "    @Override\n    protected void onCreate(Bundle savedInstanceState) {"
    method = (
        "    /* The original launcher remains untouched. The x86 DirectX DLL is\n"
        "     * bundled in the APK and copied only when the selected GOG folder lacks it. */\n"
        "    private void installBundledD3dx() {\n"
        "        String game = getIntent().getStringExtra(\"game\");\n"
        "        if (game == null) return;\n"
        "        File target = new File(game, \"d3dx9_38.dll\");\n"
        "        if (target.isFile() && target.length() > 0) return;\n"
        "        File temp = new File(game, \"d3dx9_38.dll.tmp\");\n"
        "        try (java.io.InputStream in = getAssets().open(\"d3dx9_38.dll\");\n"
        "             java.io.OutputStream out = new java.io.FileOutputStream(temp)) {\n"
        "            byte[] buffer = new byte[65536];\n"
        "            for (int n; (n = in.read(buffer)) != -1;) out.write(buffer, 0, n);\n"
        "            out.flush();\n"
        "        } catch (Exception e) {\n"
        "            temp.delete();\n"
        "            android.util.Log.e(\"FalloutGOG\", \"Could not copy bundled d3dx9_38.dll\", e);\n"
        "            return;\n"
        "        }\n"
        "        if (target.exists() && !target.delete()) {\n"
        "            temp.delete();\n"
        "            android.util.Log.e(\"FalloutGOG\", \"Could not replace empty d3dx9_38.dll\");\n"
        "            return;\n"
        "        }\n"
        "        if (!temp.renameTo(target)) {\n"
        "            temp.delete();\n"
        "            android.util.Log.e(\"FalloutGOG\", \"Could not install d3dx9_38.dll in game folder\");\n"
        "        }\n"
        "    }\n\n"
    )
    source = replace_once(source, method_anchor, method + method_anchor, "add bundled DirectX staging")
    write(path, source)


def main() -> None:
    launcher_blob = verify_original_launcher()
    prepare_gradle()
    prepare_runtime_package_path()
    prepare_d3dx_staging()
    if git("hash-object", "android/app/src/main/java/com/tj/oblivion/LauncherActivity.java") != launcher_blob:
        raise SystemExit("The original launcher changed during GOG preparation.")
    print("Prepared the GOG app identity and bundled x86 DirectX staging.")
    print("The official 0.10.3 source and original LauncherActivity.java remain unchanged.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG preparation failed: {error}", file=sys.stderr)
        raise
