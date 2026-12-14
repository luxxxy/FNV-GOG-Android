"""Stage the GOG-only audio changes in the pinned 0.10.4 submodule."""
from pathlib import Path
import hashlib
import subprocess

source = Path(__file__).resolve().parent
port = source.parents[1] / "port"
files = ("runtime/dshow.c", "runtime/dsound.c", "runtime/oblivion_shims.c")
git = ["git", "-C", str(port)]
subprocess.run([*git, "diff", "--exit-code", "HEAD", "--", *files], check=True)
headers = {}
for name in ("nv_music.h", "dr_mp3.h"):
    dest = port / "runtime" / name
    if dest.exists():
        raise SystemExit(f"Unexpected pre-existing audio header {dest}")
    headers[name] = (source / name).read_bytes().replace(b"\r\n", b"\n")

if hashlib.sha256(headers["dr_mp3.h"]).hexdigest() != "bd539c0cafee96a73b6075607aa3caae375ca1eda7eeb8479b87b33b16212570":
    raise SystemExit("Unexpected dr_mp3 version")
patch = (source / "playback.patch").read_bytes().replace(b"\r\n", b"\n")
subprocess.run([*git, "apply", *(f"--include={p}" for p in files), "-"], input=patch, check=True)
for name, data in headers.items():
    (port / "runtime" / name).write_bytes(data)
print("Staged New Vegas MMIO and DirectShow playback in the DirectSound mixer.")
