# Jedna kopia każdego pliku

W pełnym ZIP PageVM DEV.4 każde z dwóch drzew `voice/` i `public/voice/` ma własną kopię modelu polskiej mowy oraz narzędzi eSpeak NG. Można zachować pełny zestaw aplikacji i przechowywać tę samą zawartość raz. Służy do tego opcjonalny magazyn `.pvmstore`.

## Użycie z posiadaną paczką

Z katalogu `pagevm` wskaż własny ZIP i nową nazwę pliku wynikowego. Wystarczy Python 3.10+ z biblioteką standardową. W systemie Windows możesz zastąpić `python3` przez `py -3`.

```sh
python3 light/compact.py compact PageVM-0.16.0-dev.4.zip kopia.pvmstore
python3 light/compact.py restore kopia.pvmstore odzyskany.zip
```

Pliki wynikowe muszą mieć nowe nazwy. Po odtworzeniu rozpakuj `odzyskany.zip` i postępuj zgodnie z instrukcją jego wydania. Nie trzeba kompaktować nowej, lekkiej paczki, aby ją uruchomić. Narzędzie nie pobiera plików i nie usuwa oryginału. Na próbę w obie strony warto mieć co najmniej 1 GB wolnego miejsca oprócz wejściowego ZIP. System plików w katalogu docelowym musi umożliwiać utworzenie twardego dowiązania do gotowego pliku.

## Rozmiar i czas

W teście lokalnym na Linux x86_64 z Pythonem 3.12.16 zachowano 1672 wpisy, w tym 53 pliki wykonywalne. Były wśród nich 1404 różne treści i 268 kolejnych wystąpień. Po odtworzeniu zgadzały się kolejność i nazwy wpisów, uprawnienia Unix, czas modyfikacji z nagłówka ZIP oraz SHA-256 całej zawartości każdego wpisu.

| Miara | Wynik |
|---|---:|
| Wejściowy ZIP DEV.4 | 451 357 656 B |
| Archiwum po deduplikacji | 349 522 476 B |
| Oszczędność po uwzględnieniu indeksu | 101 835 180 B (22,56%) |
| Odtworzony ZIP | 451 357 656 B |
| Pierwsza próba wraz z weryfikacją, compact / restore | 15,496 s / 19,234 s |
| Najwyższy RSS procesu w pierwszej próbie | 19 936 KiB |
| Mediana compact po rozgrzewce, 3 pomiary | 15,557 s |
| Mediana restore po rozgrzewce, 3 pomiary | 16,212 s |

Trzy największe usunięte kopie to model polskiej mowy (53,16 MB), źródła eSpeak NG (16,32 MB) i jego moduł WASM (9,15 MB). Samodzielny `Pulpit.html` nadal zajmuje w ZIP 80,54 MB. Narzędzie łączy wyłącznie powtórzenia całych plików. Nie analizuje danych osadzonych w HTML, kodu Base64 ani wnętrza ISO.

Zysk dotyczy jednej przechowywanej lub przesyłanej kopii. Przy jednoczesnym zachowaniu ZIP i magazynu zużycie sumuje się. Po odtworzeniu pełnego drzewa aplikacji wraca pierwotna liczba plików. Rozmiar warstw Dockera, narzut RAM i koszt startu Chromium pozostają osobnymi zagadnieniami. Mniejszy rozmiar dystrybucji działającej od razu zapewnia wydzielenie opcjonalnych silników oraz modeli.

## Odtwarzanie i ograniczenia

Magazyn jest kontenerem ZIP z indeksem `index.json` w formacie `pagevm.store/1` i obiektami `blobs/<sha256>`. Zawartość jest przetwarzana porcjami 256 KiB. Przy tworzeniu i odtwarzaniu wykonywana jest kontrola CRC i SHA-256, również po ponownym otwarciu pliku wynikowego. Narzędzie czyta wpisy bez rozpakowywania ich do systemu plików. Odmawia ścieżek bezwzględnych, przejść do katalogu nadrzędnego, kolizji nazw, dowiązań i specjalnych trybów Unix. Nie uruchamia aplikacji z archiwum.

Obsługiwane są pojedyncze klasyczne ZIP bez szyfrowania, ze zwykłymi plikami i katalogami, bez kompresji lub z Deflate. Obowiązują limity 8192 wpisów, 256 MiB na wpis, 1536 MiB treści, 2 GiB archiwum, 4 MiB indeksu i 4 MiB katalogu centralnego. Komentarze i dodatkowe pola ZIP pomija się. W badanej paczce SHA-256 odtworzonego ZIP zgadzał się z oryginałem w próbie wstępnej, podczas rozgrzewki i we wszystkich trzech powtórzeniach. Sam magazyn może różnić się między uruchomieniami datą utworzenia indeksu. Inne archiwa, narzędzia i wersje kompresora mogą dać inne bajty nagłówków lub strumieni Deflate. Przechowuj oryginał, jeżeli istotny jest podpis samego kontenera. Przed uruchomieniem zweryfikuj źródło aplikacji. Indeks magazynu nie jest podpisem wydawcy.

## Powtarzanie pomiaru

Wyniki i dziesięć największych wpisów oraz grup powtórzeń znajdują się w [bench/compact.json](bench/compact.json). Wartości w głównej części JSON opisują pierwszą próbę. Pole `series` zawiera osobną rozgrzewkę i trzy pomiary. Czasy zależą od nośnika, zawartości i obciążenia hosta. Zmierz je na własnym komputerze. Drugie polecenie używa wskazanego katalogu roboczego i po każdej próbie usuwa tylko utworzone przez siebie tymczasowe archiwa. Pomiar obejmuje uruchomienie CLI oraz weryfikację danych. Dodatkowe porównanie skrótu całego ZIP odbywa się poza mierzonym czasem.

```sh
python3 -B light/test_compact.py
python3 -B light/test_compact.py --measure PageVM-0.16.0-dev.4.zip .
```
