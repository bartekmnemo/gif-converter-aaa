GIF CONVERTER AAA
=================
Konwersja plików wideo do GIF na komputerze. Po zainstalowaniu narzędzi
konwersja i podgląd działają bez połączenia z internetem.

URUCHOMIENIE
1. Rozpakuj cały folder i uruchom START.bat.
2. Jeśli brakuje Pythona 3.9+ z Tkinter, FFmpeg lub FFprobe, uruchom
   INSTALL.bat. Instaluje składniki przez WinGet i wymaga internetu.
   Polecenie START.bat --check pokazuje, czy narzędzia są dostępne.
3. Przy ręcznej instalacji Pythona pozostaw zaznaczoną opcję Tcl/Tk.
   Z pakietu FFmpeg umieść ffmpeg.exe i ffprobe.exe obok START.bat lub
   w podfolderze bin. Możesz także wskazać ffmpeg.exe w aplikacji.
   Python: https://www.python.org/downloads/windows/
   FFmpeg: https://ffmpeg.org/download.html

PRACA Z FILMAMI
- Dodaj filmy przyciskiem, przeciągnij je z Eksploratora do okna lub upuść
  na START.bat. Kolejka obsługuje m.in. MP4, MOV, MKV, WebM i GIF.
- Wybierz film z kolejki. Suwak pokazuje klatkę z wybranego czasu.
  Przyciski pod suwakiem ustawiają początek lub koniec fragmentu.
  Możesz też wpisać sekundy albo czas GG:MM:SS.sss. Pusty koniec oznacza
  koniec filmu. Każdy film ma własny zakres.
- Wybierz preset albo ustaw wymiary, liczbę klatek na sekundę i limit MB.
  Puste wymiary oznaczają oryginalną rozdzielczość. Jeden wymiar zachowuje
  proporcje. Ustawienia eksportu dotyczą całej kolejki.
- Paletę, dithering, skalowanie, zapętlenie i tryb pixel art znajdziesz
  w ustawieniach zaawansowanych. GIF zapisuje opóźnienie klatek w setnych
  sekundy, więc odtwarzacz może zmienić odczuwalną płynność.
- Jeśli GIF przekracza limit, program kolejno zmniejsza rozdzielczość lub
  FPS. Gdy limit jest zbyt niski, dany film otrzymuje stan „Błąd”, a program
  przechodzi do następnego.
- Domyślnie wyniki trafiają obok filmów. Istniejące pliki zachowują swoją
  nazwę i zawartość. Wybierz w kolejce zapisany film, aby otworzyć GIF-a
  lub pokazać go w Eksploratorze. Szczegóły pokazują ścieżkę, rozdzielczość,
  ustawione FPS i rozmiar wyniku.
- Anulowanie zatrzymuje bieżącą konwersję. Dotychczas zapisane wyniki
  są nadal dostępne.

INTERFEJS
- W menu Motyw wybierz motyw jasny, ciemny albo zgodny z ustawieniem
  systemu Windows. Program zapamiętuje motyw, ręcznie wskazany FFmpeg
  i ostatnie użyte ustawienia eksportu.
- Ctrl+O dodaje filmy, Ctrl+Enter rozpoczyna konwersję, Delete usuwa
  zaznaczone w kolejce filmy, Esc anuluje pracę, a F5 odświeża podgląd.
