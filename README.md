# GIF Converter AAA

Aplikacja Windows do lokalnej konwersji wideo na GIF. Wybierz fragment filmu
na osi czasu, dodaj kolejne pliki do kolejki i ustaw rozmiar, liczbę klatek
lub limit pliku. Filmy pozostają na komputerze.

## Pobieranie i uruchomienie

1. Pobierz paczkę `GIFConverterAAA-Windows-x64.zip` z [GitHub Releases](https://github.com/bartekmnemo/gif-converter-aaa/releases/latest).
2. Rozpakuj ją i uruchom `GIFConverterAAA.exe`. Paczka zawiera środowisko Pythona.
3. Przy pierwszym uruchomieniu, jeśli aplikacja zgłosi brak FFmpeg, zamknij ją
   i uruchom dołączony `Install-FFmpeg.bat`. Skrypt pobiera FFmpeg i FFprobe
   przez WinGet po potwierdzeniu. Następnie otwórz ponownie EXE. Ręczna
   alternatywa to umieszczenie `ffmpeg.exe` i `ffprobe.exe` obok aplikacji
   albo wskazanie `ffmpeg.exe` przyciskiem **FFmpeg** w oknie.

Wymagania paczki to Windows 10 lub 11 w wersji x64. Instalacja FFmpeg przez
WinGet wymaga internetu. Gotowa aplikacja konwertuje offline.

EXE jest niepodpisany cyfrowo. Windows może wyświetlić ostrzeżenie SmartScreen.
Wydanie zawiera sumy SHA-256 paczki i pliku EXE. Sumę paczki obliczysz
poniższym poleceniem w PowerShellu.

```powershell
Get-FileHash .\GIFConverterAAA-Windows-x64.zip -Algorithm SHA256
```

Porównaj wynik z wartością w pliku `SHA256SUMS.txt` z tego samego wydania.

## Funkcje

- Przeciąganie plików z Eksploratora, kolejka i osobne przycinanie każdego filmu.
- Podgląd wybranej klatki i oznaczenie zakresu na osi czasu.
- Presety, skalowanie, palety, dithering, zapętlenie i tryb pixel art.
- Opcjonalny limit rozmiaru z ponawianiem konwersji przy mniejszej rozdzielczości
  lub liczbie klatek. Po wyczerpaniu prób wpis w kolejce pokazuje błąd.
- Jasny, ciemny i systemowy motyw oraz zapamiętywanie ostatnich ustawień.
- Otwieranie wyniku z kolejki i osobny dziennik konwersji.

Skróty to Ctrl+O do dodania filmów, Ctrl+Enter do rozpoczęcia konwersji,
Delete do usunięcia zaznaczenia z kolejki i Esc do anulowania konwersji.

## Uruchomienie z kodu

Zainstaluj Python 3.9 lub nowszy z Tcl/Tk oraz FFmpeg i FFprobe. Uruchom
`START.bat`. Polecenie `START.bat --check` sprawdza dostępność składników.
W razie potrzeby `INSTALL.bat` może je doinstalować przez WinGet.

## Zbudowanie EXE

Poniższe polecenia są przeznaczone dla PowerShella na Windowsie x64
z zainstalowanym Pythonem x64.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build-release.ps1 -Python .\.venv\Scripts\python.exe
```

EXE, paczka ZIP i sumy kontrolne trafiają do `dist`. Numer użyty w metadanych
EXE pochodzi z `RELEASE_VERSION`.

## Licencja

Kod projektu jest dostępny na [licencji MIT](LICENSE). Informacje o
składnikach dołączonych do paczki są w [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
