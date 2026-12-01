#!/usr/bin/env bash
set -euo pipefail

if [[ ${MSYSTEM:-} != UCRT64 || $# -ne 2 ]]; then
    echo "Usage (MSYS2 UCRT64): bash build-ffmpeg.sh <ffmpeg-9.1 source> <zlib-1.4 source>" >&2
    exit 2
fi

ffmpeg_dir=$(realpath "$1")
zlib_dir=$(realpath "$2")
jobs=${BUILD_JOBS:-8}

make -C "$zlib_dir" -f win32/Makefile.gcc -j "$jobs" libz.a CC=gcc AR=ar RC=windres

cd "$ffmpeg_dir"
zlib_relative=$(realpath --relative-to="$ffmpeg_dir" "$zlib_dir")
./configure \
    --arch=x86_64 --target-os=mingw32 \
    --disable-autodetect --disable-network --disable-doc --disable-debug --disable-ffplay \
    --disable-gpl --disable-nonfree --disable-version3 \
    --disable-encoders --enable-encoder=gif,png --enable-zlib \
    --extra-cflags="-I$zlib_relative" \
    --extra-ldflags="-L$zlib_relative -static -static-libgcc"
make -j "$jobs" ffmpeg.exe ffprobe.exe
