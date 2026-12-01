# Składniki innych autorów

Paczka Windows zawiera Python, Tcl/Tk, FFmpeg i zlib. Pliki licencyjne są
w katalogu `notices`. Licencja MIT w tym repozytorium dotyczy kodu projektu.

- **Python** jest udostępniany przez Python Software Foundation. [Licencja Pythona](https://docs.python.org/3/license.html)
- **Tcl/Tk** odpowiada za interfejs. [Licencja Tcl/Tk](https://www.tcl-lang.org/software/tcltk/license.html)
- **PyInstaller** tworzy paczkę Windows. [Licencja i wyjątek dystrybucyjny](https://pyinstaller.org/en/stable/license.html)
- **FFmpeg i FFprobe 9.1** działają jako osobne programy w licencji LGPL
  2.1 lub nowszej. Dołączony tekst licencji to `notices/FFmpeg-LGPL-2.1.txt`.
  [Informacje licencyjne FFmpeg](https://ffmpeg.org/legal.html)
- **zlib 1.4** jest dołączony do kompilacji FFmpeg dla obsługi PNG.
  Tekst licencji jest w `notices/zlib-LICENSE.txt`. [Licencja zlib](https://zlib.net/zlib_license.html)

Odpowiadające źródła obu składników oraz polecenia budowy są w
`FFmpeg-and-zlib-source.zip`, dołączonym do paczki Windows i osadzonym w EXE.
Z poziomu aplikacji wybierz **Zaawansowane → Zapisz źródła FFmpeg i zlib**.
