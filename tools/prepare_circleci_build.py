from pathlib import Path
import shutil

ROOT = Path.cwd()
def replace_once(path, old, new, label):
    src = path.read_text(encoding="utf-8")
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    path.write_text(src.replace(old, new, 1), encoding="utf-8")

# Include the runtime-reported GOG function in the original port's discovery pass.
discover = ROOT / "port/tools/discover.py"
src = discover.read_text(encoding="utf-8")
if "import os" not in src:
    if "import json" not in src:
        raise SystemExit("Could not locate discover.py imports")
    src = src.replace("import json", "import json\nimport os", 1)
old = "CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress + s.Misc_VirtualSize)"
new = ("CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress +\n"
       "         (max(s.Misc_VirtualSize, s.SizeOfRawData) if NEW_BASE is None else s.Misc_VirtualSize))")
if src.count(old) != 1:
    raise SystemExit("Could not locate executable-section range definition")
src = src.replace(old, new, 1)
old = "    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}"
new = """    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}
    # Runtime-reported GOG roots are resolved against the actual PE image base.
    if NEW_BASE is None:
        for item in os.environ.get("FNV_EXTRA_ROOTS", "").split(","):
            if item.strip():
                reported = int(item.strip(), 0)
                candidates = (reported, BASE + reported)
                addr = next((candidate for candidate in candidates if in_text(candidate)), None)
                if addr is None:
                    ranges = ", ".join("0x%08X-0x%08X" % pair for pair in CODE)
                    raise SystemExit("GOG root 0x%08X not in executable code; image base 0x%08X; code ranges: %s" % (reported, BASE, ranges))
                roots.add(addr)
                print("forced executable root 0x%08X (reported 0x%08X)" % (addr, reported), flush=True)"""
if src.count(old) != 1:
    raise SystemExit("Could not locate function-discovery roots")
discover.write_text(src.replace(old, new, 1), encoding="utf-8")

# Register GOG's mixed-case GalaxyWrp imports against the known offline Steam shims.
shim_path = ROOT / "port/runtime/marvel_shims.c"
src = shim_path.read_text(encoding="utf-8")
anchor = "SHIM(SteamAPI_IsSteamRunning) { RETC(1); }"
if src.count(anchor) != 1:
    raise SystemExit("Original SteamAPI_IsSteamRunning shim not found uniquely")
aliases = [
    'SHIM(SteamApi_RestartAppIfNecessary) { RETC(0); }',
    'SHIM(SteamApi_Init) { LOG("SteamApi_Init: offline stub"); RETC(1); }',
    'SHIM(SteamApi_Shutdown) { RETC(0); }',
    'SHIM(SteamApi_RunCallbacks) { RETC(0); }',
    'SHIM(SteamApi_RegisterCallback) { RETC(0); }',
    'SHIM(SteamApi_UnregisterCallback) { RETC(0); }',
    'SHIM(SteamApi_IsSteamRunning) { RETC(1); }',
]
insert = anchor + "\n" + "\n".join(aliases)
src = src.replace(anchor, insert, 1)
registration = '    S("steam_api.dll", SteamAPI_RestartAppIfNecessary)'
if src.count(registration) != 1:
    raise SystemExit("Original Steam API registration marker not found uniquely")
entries = [
 ' S("GalaxyWrp.dll", SteamAPI_RestartAppIfNecessary)', ' S("GalaxyWrp.dll", SteamAPI_Init)',
 ' S("GalaxyWrp.dll", SteamAPI_Shutdown)', ' S("GalaxyWrp.dll", SteamAPI_RunCallbacks)',
 ' S("GalaxyWrp.dll", SteamAPI_RegisterCallback)', ' S("GalaxyWrp.dll", SteamAPI_UnregisterCallback)',
 ' S("GalaxyWrp.dll", SteamUser)', ' S("GalaxyWrp.dll", SteamApps)', ' S("GalaxyWrp.dll", SteamUtils)',
 ' S("GalaxyWrp.dll", SteamUserStats)', ' S("GalaxyWrp.dll", SteamRemoteStorage)', ' S("GalaxyWrp.dll", SteamFriends)',
 ' S("GalaxyWrp.dll", SteamAPI_IsSteamRunning)', ' S("GalaxyWrp.dll", SteamApi_RestartAppIfNecessary)',
 ' S("GalaxyWrp.dll", SteamApi_Init)', ' S("GalaxyWrp.dll", SteamApi_Shutdown)',
 ' S("GalaxyWrp.dll", SteamApi_RunCallbacks)', ' S("GalaxyWrp.dll", SteamApi_RegisterCallback)',
 ' S("GalaxyWrp.dll", SteamApi_UnregisterCallback)', ' S("GalaxyWrp.dll", SteamApi_IsSteamRunning)',
]
for entry in entries:
    if entry not in src:
        src = src.replace(registration, registration + "\n" + entry, 1)
shim_path.write_text(src, encoding="utf-8")

# Fail early if any static import from the GOG executable lacks a registered shim.
import pefile
pe = pefile.PE(str(ROOT / "game/FalloutNV.exe"))
shim_source = shim_path.read_text(encoding="utf-8")
gog_imports = []
for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
    if (entry.dll or b"").decode("ascii", "replace").lower() != "galaxywrp.dll":
        continue
    for imp in entry.imports:
        if imp.name is None:
            gog_imports.append("ordinal #" + str(imp.ordinal))
        else:
            gog_imports.append(imp.name.decode("ascii", "replace"))
if not gog_imports:
    raise SystemExit("No static GalaxyWrp.dll imports found in the supplied GOG executable.")
missing = [name for name in gog_imports if name.startswith("ordinal #") or
           ('S("GalaxyWrp.dll", ' + name + ')') not in shim_source]
if missing:
    raise SystemExit("Unshimmed GalaxyWrp imports: " + ", ".join(missing))
print("Verified GalaxyWrp imports:", len(gog_imports), flush=True)

# Bundle d3dx9_38.dll and install it automatically into a selected game folder.
game_dll = ROOT / "game/d3dx9_38.dll"
assets = ROOT / "port/android/app/src/main/assets"
assets.mkdir(parents=True, exist_ok=True)
shutil.copy2(game_dll, assets / game_dll.name)
java = ROOT / "port/android/app/src/main/java/com/tj/oblivion/LauncherActivity.java"
src = java.read_text(encoding="utf-8")
method = """    /* The DirectX helper is supplied by this APK for GOG installs that omit it. */
    private void installBundledDirectXDll(String path) {
        if (path == null) return;
        File dir = new File(path);
        if (!dir.isDirectory() || findCi(dir, "d3dx9_38.dll") != null) return;
        File target = new File(dir, "d3dx9_38.dll");
        try (java.io.InputStream in = getAssets().open("d3dx9_38.dll");
             FileOutputStream out = new FileOutputStream(target)) {
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) != -1; ) out.write(buffer, 0, n);
        } catch (Exception e) {
            folderStatus.setText("Could not install bundled DirectX file: " + e.getMessage());
        }
    }

"""
if "private void installBundledDirectXDll(String path)" not in src:
    anchor = "    private void refreshFolder() {"
    if src.count(anchor) != 1:
        raise SystemExit("Could not locate refreshFolder() in LauncherActivity")
    src = src.replace(anchor, method + anchor, 1)
call = "        installBundledDirectXDll(path);"
if call not in src:
    anchor = '        String path = prefs.getString("folder", null);'
    if src.count(anchor) != 1:
        raise SystemExit("Could not locate selected game folder in LauncherActivity")
    src = src.replace(anchor, anchor + "\n" + call, 1)
java.write_text(src, encoding="utf-8")
# Preserve the same stage timeout and progress diagnostics as the GitHub Actions build.
regen = ROOT / "port/tools/regen_gen_falloutnv.py"
src = regen.read_text(encoding="utf-8").replace("\r\n", "\n")
old = """def run(*args, cwd=ROOT):
    print(">", " ".join(args), flush=True)
    subprocess.check_call([sys.executable, *args], cwd=cwd, env=dict(os.environ, LIFT_GAME="falloutnv"))"""
new = """def run(*args, cwd=ROOT):
    label = " ".join(args)
    print("BEGIN native-code pass: " + label, flush=True)
    try:
        subprocess.run([sys.executable, *args], cwd=cwd,
                       env=dict(os.environ, LIFT_GAME="falloutnv"),
                       check=True, timeout=1500)
    except subprocess.TimeoutExpired:
        sys.exit("TIMEOUT: native-code pass exceeded 25 minutes: " + label)
    print("DONE native-code pass: " + label, flush=True)"""
if src.count(old) != 1:
    raise SystemExit("Could not locate generator run() function")
regen.write_text(src.replace(old, new, 1), encoding="utf-8")

src = discover.read_text(encoding="utf-8").replace("\r\n", "\n")
old = "        while True:\n            if a in seen_insn:"
new = """        scan_steps = 0
        while True:
            scan_steps += 1
            if scan_steps % 100000 == 0:
                print("DISCOVER progress: function 0x%08X, instructions %d, blocks %d" % (start, scan_steps, len(blocks)), flush=True)
            if a in seen_insn:"""
if src.count(old) != 1:
    raise SystemExit("Could not locate instruction scan loop")
src = src.replace(old, new, 1)
old = """    funcs = {}
    work = deque(sorted(roots))
    data_roots = set(roots)
    while work:
        f = work.popleft()"""
new = """    funcs = {}
    work = deque(sorted(roots))
    data_roots = set(roots)
    root_count = 0
    while work:
        root_count += 1
        if root_count % 1000 == 0:
            print("DISCOVER root queue: processed %d, functions %d, pending %d" % (root_count, len(funcs), len(work)), flush=True)
        f = work.popleft()"""
if src.count(old) != 1:
    raise SystemExit("Could not locate main root-processing loop")
src = src.replace(old, new, 1)
old = """    def explore_all(work):
        while work:
            f = work.popleft()"""
new = """    def explore_all(work):
        closure_count = 0
        while work:
            closure_count += 1
            if closure_count % 1000 == 0:
                print("DISCOVER relocation closure: processed %d, functions %d, pending %d" % (closure_count, len(funcs), len(work)), flush=True)
            f = work.popleft()"""
if src.count(old) != 1:
    raise SystemExit("Could not locate relocation closure loop")
discover.write_text(src.replace(old, new, 1), encoding="utf-8")

print("CircleCI GOG source preparation completed.")
