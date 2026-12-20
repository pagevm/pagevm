# Przenoszenie własnych plików do PageVM

Do wygenerowania paczki użyj Pythona 3.10 lub nowszego na swoim komputerze. Moduł korzysta wyłącznie z biblioteki standardowej. Wykonuj polecenia w katalogu `pagevm`. W systemie Windows z launcherem Pythona możesz użyć `py -3` zamiast `python3`.

## Jeden plik do przeniesienia

Przykład z własnym kalkulatorem HTML z osadzonym kodem i stylami.

```sh
python3 light/portable.py pack kalkulator.html --name "Kalkulator kosztów" -o koszty.pageapp.json
python3 light/portable.py inspect koszty.pageapp.json
```

Przenieś do PageVM tylko wynikowy plik `koszty.pageapp.json`. Polecenie `inspect` wypisuje metadane, rozmiar i sumę po ponownym odczycie. Zawartość aplikacji nie trafia do terminala. Pliki źródłowe i istniejące paczki pozostają bez zmian. Bez opcji `-o` nowa paczka powstaje w bieżącym katalogu. Ścieżki z odstępami otocz cudzysłowami.

Dokument i zakładkę można spakować oddzielnie.

```sh
python3 light/portable.py pack raport.csv --name "Dane z pomiaru"
python3 light/portable.py pack https://www.debian.org/ --name "Debian"
```

Skrót przechowuje tylko adres. Pakowanie i kontrola działają offline. Samo otwarcie witryny wymaga łączności. Wybierz stabilny publiczny adres domenowy HTTPS bez hasła, IP, zapytania, fragmentu i niestandardowego portu. Przed przekazaniem pliku sprawdź, czy ścieżka nie zawiera identyfikatora prywatnej sesji. Moduł sprawdza składnię, bez rozwiązywania nazwy DNS i bez kontaktu z witryną.

## Jak wybrać metodę

| Co jest na komputerze | Co przenieść | Co trzeba przygotować osobno |
|---|---|---|
| Aplikacja HTML i JS | Pojedynczy `.html` lub `.htm` z kodem, CSS i grafiką w środku | W projekcie wieloplikowym najpierw przygotuj jednoplikowy eksport offline. Odwołania do sąsiednich plików nie są dołączane. |
| Notatnik, Markdown | `.txt`, `.md`, `.markdown` w UTF-8 | Tekst dokumentu. Makra i wtyczki pozostają na komputerze. |
| Arkusz kalkulacyjny | `.csv` w UTF-8 dla jednego arkusza | Zachowaj oryginał z formułami i formatowaniem. Przy otwieraniu obcego CSV w arkuszu potraktuj pola jako tekst. |
| Aplikacja internetowa | Zakładka HTTPS | Zaloguj się na miejscu. Sesje, cookies, hasła i rozszerzenia przeglądarki nie są kopiowane. |
| Program Linux, Windows, macOS lub Android | Dane użytkownika w obsługiwanym formacie albo adres wersji WWW | Zainstaluj zgodną wersję programu na właściwym systemie lub przygotuj oddzielną usługę z własnym API. Importer nie konwertuje plików EXE, APK, pakietów APP, instalatorów i programów ELF. |

## Kontrakt danych

Paczka jest jednym obiektem JSON w UTF-8 z dokładnie pięcioma polami tekstowymi.

| Pole | Znaczenie |
|---|---|
| `schema` | `pagevm.pageapp/1` |
| `kind` | `html`, `markdown`, `text`, `csv` lub `url` |
| `name` | Etykieta o długości do 80 znaków. Nie używaj jej do budowy ścieżek. |
| `content` | Treść UTF-8 do 1 MiB lub adres do 2048 znaków. Przy wczytywaniu pliku CLI pomija wstępny BOM. |
| `sha256` | 64 małe znaki szesnastkowe sumy SHA-256 z bajtów UTF-8 pola `content`. |

Cała paczka może mieć do 2 MiB. Moduł odrzuca m.in. powtórzone pola, dowiązania, segmenty ścieżki `..`, dane z niedozwolonymi znakami sterującymi i nagłówki MZ, ELF lub ZIP. Przy problemie ze ścieżką użyj fizycznego katalogu w prywatnym folderze bez dowiązań. W Windows unikaj udziałów sieciowych i punktów ponownej analizy. Testy automatyczne przeprowadzono na Linuksie x86-64 z Pythonem 3.12 i 3.13. Obsługa macOS i Windows wymaga prób na tych systemach.

## Zaufanie i uprawnienia

Suma sprawdza zgodność treści z deklaracją. Osoba modyfikująca paczkę może też zmienić typ, metadane i sumę. Sprawdzaj źródło przed otwarciem. Dla wdrożeń zespołowych zatwierdzaj pełny plik z zaufanego katalogu, w tym jego typ i wydawcę. Nie umieszczaj kluczy API ani prywatnych danych logowania w kodzie i dokumentach.

Moduł nie uruchamia kodu ani nie odczytuje profilu przeglądarki. Aplikacji HTML nie należy otwierać w kontekście strony administracyjnej. Użyj izolowanej ramki bez wspólnego pochodzenia i uprawnień do usług gospodarza. Kod wymagający sieci, modułów z CDN, trwałego magazynu lub połączeń z urządzeniem może wymagać osobnej integracji. Tekst i Markdown wyświetlaj bez interpretowania surowych znaczników HTML.

W kodzie serwera limituj żądania przed wczytaniem i używaj `read_package(data)` na otrzymanych bajtach. Funkcja `make_package(source, name)` otwiera plik lokalny i jest przeznaczona do obsługi CLI. Nie przekazuj do niej ścieżek przesyłanych przez klientów. Własne rozszerzenia i operacje między aplikacjami zatwierdzaj oddzielnie od importu.

Testy można uruchomić poleceniem `python3 -B light/test_portable.py`.
