# Budowa FFmpeg i FFprobe dla Windows x64

GIF Converter AAA uruchamia FFmpeg i FFprobe jako osobne procesy. Wersja
Windows zawiera FFmpeg 9.1 skompilowany z zlib 1.4 do obsługi PNG.
Skrypt kompilacji zapisuje pliki `ffmpeg.exe` i `ffprobe.exe` w katalogu
źródeł FFmpeg. Archiwa upstream pozostają bez zmian.

## Źródła

| Archiwum | SHA-256 |
| --- | --- |
| [ffmpeg-9.1.tar.xz](https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz) | `1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433` |
| [zlib-1.4.tar.xz](https://zlib.net/zlib-1.4.tar.xz) | `4f11c512053d7bab8d9e9b89bde3575add3e4c50a383b42ef6cb837035fc5a7c` |

Archiwum FFmpeg można dodatkowo zweryfikować jego
[podpisem PGP](https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz.asc).
Instrukcja weryfikacji i odcisk klucza znajdują się na
[stronie projektu FFmpeg](https://ffmpeg.org/download.html#releases).

## Kompilacja

Zainstaluj narzędzia w powłoce MSYS2 UCRT64.

```bash
pacman -S --needed make mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-nasm
```

W katalogu repozytorium umieść oba archiwa w `.build/ffmpeg-build`.
Poniższe polecenia rozpakowują źródła i budują pliki Windows x64.

```bash
tar -xJf .build/ffmpeg-build/ffmpeg-9.1.tar.xz -C .build/ffmpeg-build
tar -xJf .build/ffmpeg-build/zlib-1.4.tar.xz -C .build/ffmpeg-build
bash build-ffmpeg.sh .build/ffmpeg-build/ffmpeg-9.1 .build/ffmpeg-build/zlib-1.4
```

Programy można zbudować także w innym katalogu. W takim przypadku użyj
`build-release.ps1 -MediaBuildDirectory <katalog>` i wskaż katalog
z wymienionymi archiwami oraz rozpakowanymi i skompilowanymi źródłami.
