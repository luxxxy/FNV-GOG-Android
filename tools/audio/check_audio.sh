#!/bin/bash
set -eu
dir=$(dirname "$0")
tmp=$(mktemp -d)
gcc -std=gnu11 -O2 -fno-strict-aliasing -ffunction-sections -fdata-sections \
    -DGAME_FALLOUTNV -DGAME_FALLOUT3 -Iport/runtime -Iport/android/app/jni/sdlinc -I"$dir" \
    "$dir/test_audio.c" "$dir/test_mix.c" -Wl,--gc-sections -l:libSDL2-2.0.so.0 -lm -pthread -o "$tmp/check"
tone() { ffmpeg -loglevel error -f lavfi -i sine=frequency=440:duration=1 "$@"; }
tone -ar 44100 -ac 1 -c:a pcm_s16le "$tmp/tone.wav"
tone -ar 22050 -ac 1 -c:a libmp3lame "$tmp/mono.mp3"
tone -ar 44100 -ac 2 -c:a libmp3lame "$tmp/stereo.mp3"
"$tmp/check" "$tmp/tone.wav" "$tmp/mono.mp3" "$tmp/stereo.mp3"
