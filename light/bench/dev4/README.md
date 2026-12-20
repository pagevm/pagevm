# Autonomia bez zatwierdzania planów · PageVM 0.17.0-dev.4

20 grudnia 2026 · Linux x86-64 · polskie polecenia · [jak powtórzyć testy](REPRODUCE.md)

Po jednorazowym nadaniu uprawnień użytkownik może zlecać zadania tekstem lub głosem. Aplikacja sama wybiera kroki, sprawdza skutki i limity, wywołuje wykonawcę i weryfikuje wynik. Autonomia dotyczy ustalonego katalogu zadań na tabeli wydatków. Model nie ma uprawnień do dowolnego GUI, kont, poczty, sieci ani wykonywania swobodnych poleceń powłoki. W trybie głosowym potrzebna jest kompletna fraza z lokalnej gramatyki.

## Jak czytać pomiary

Każdy wiersz to pojedyncze wykonanie. Czasy w sekundach, z wyjątkiem planowania w ms. Całość obejmuje zlecenie z UI aż do weryfikacji. Nie jest sumą kolumn. Obejmuje także pracę interfejsu, drugi przebieg walidacji planu, komunikację i oczekiwanie na stan. W noVNC czas mierzy wewnętrzna karta od obsługi żądania, bez transportu obrazu do klienta. Pobieranie i niezależna inspekcja dokumentów odbywają się poza tym czasem. Dla próbki przez mikrofon do czasu całkowitego dochodzi nagrywanie.

Dane wejściowe w środowiskach mają różne kwoty i liczbę wierszy. Różne są także formaty wyników i procesory. Wyniki służą ocenie działania poszczególnych ścieżek. Nie wolno z nich wyliczać kosztu samego protokołu noVNC. Czasy nie są gwarancją wydajności.

| Miejsce | Zlecenie | Całość | Mowa | Plan ONNX (ms) | Wykonanie |
|---|---|---:|---:|---:|---:|
| Local | Próbka ODS + PDF | 4,65 | 3,30 | 6,51 | 1,26 |
| Local | Próbka DOCX + XLSX | 2,42 | 1,48 | 1,34 | 0,86 |
| Local | WAV z pliku, ODS + PDF | 2,25 | 1,45 | 1,36 | 0,78 |
| Local | Mikrofon testowy, ODS + PDF | 8,30 | 1,67 | 1,24 | 0,97 |
| Local | Tekst, suma | 0,05 | — | 0,55 | 0,00 |
| Host | Głos, ODS + PDF | 3,08 | 1,68 | 1,90 | 1,11 |
| Host | Głos, suma + OCR | 4,10 | 1,39 | 9,70 | 1,47 |
| Host | Głos, suma | 2,18 | 0,82 | 1,50 | 0,06 |
| Host | Tekst, pełny raport | 4,00 | — | 1,70 | 2,70 |
| noVNC QEMU | Głos, ODS + PDF | 315,02 | 34,78 | 16787,10 | 247,22 |
| noVNC QEMU | Głos, suma + OCR | 749,64 | 28,21 | 1055,70 | 707,82 |

## Local offline

[Zapis testu](local-voice.json) obejmuje osobny profil Chromium 158.0.8127.0, instalację z PHP CLI bez php.ini i uruchomienie Writera w 8,68 s. Następnie test zatrzymał PHP i zamknął Chromium, po czym ponownie uruchomił przeglądarkę z wyłączoną siecią. Start edytora z Service Workera zajął 6,64 s. Nie wykryto żądań do zewnętrznych usług przez stronę testową. Liczba poprawnie wykonanych zleceń wyniosła 5, a oczekiwanych odmów 5. Zbadano treść pobranych dokumentów, weryfikację wyniku i brak akceptacji pośredniej. Niezapisana treść Writera przetrwała zadania. Cofnięcie uprawnień i ponowne otwarcie przywróciły ręczne zatwierdzanie.

[Profil zasobów](local-resources.json) obejmuje cały test wraz z instalacją, restartami, PHP, narzędziem testującym oraz Chromium. Maksymalna suma RSS procesów wyniosła 1982,96 MiB. To wskaźnik z próbek co ok. 250 ms, który liczy strony współdzielone wielokrotnie. Wynik CPU z wait może nie obejmować odłączonych procesów potomnych. Nie porównuj tych liczb bezpośrednio z cgroup kontenera.

Wcześniejsze próby ujawniły błędy instalacji przy równoległym pobieraniu dużych zasobów i przerwanie karty przy wielu operacjach. Zmieniono ładowanie dużych zasobów na sekwencyjne, dodano weryfikację ich skrótów i kończenie procesu STT przed tworzeniem dokumentów. W teście z wirtualnym mikrofonem Chromium wymagał dodatkowo włączenia symulacji okna zgody na nagrywanie. Te opcje dotyczą wyłącznie izolowanego testu.

## Docker Compose i noVNC

QEMU TCG bez KVM, dwa emulowane vCPU, 936 MiB RAM dla gościa i 384 MiB wymiany. Docker Engine 27.5.1, Compose 2.26.1, profil `--auto`, gateway i desktop, TigerVNC, Chromium w kiosku. Hostowy Chromium z Playwright kontrolował noVNC kliknięciami na płótnie RFB. Uprawnienia nadano raz. Oba nagrania pochodziły z przycisków próbek. W zestawieniu sumowano pięć pozycji. Oczekiwano 1400,00 zł. Ustawiono `PAGEVM_INTERNET=0` i izolację sieci gościa. Transport klienta noVNC odbywał się przez lokalne przekierowanie portu. Obraz pulpitu i kod zadania zachowano w odrębnych warstwach.

Użyto przygotowanego obrazu laboratoryjnego. Zależności automatyzacji, w tym Vosk, model PL, Playwright, Tesseract i PyUNO, zamontowano dodatkowo tylko do odczytu. W porównaniu z dystrybucyjnym Compose zmienia to ścieżki bibliotek. Nie wykonywano czystego pobrania obrazów z rejestrów. Przy dużym obciążeniu pamięci pierwsze próby w emulatorze kończyły się kodem 137. Sama przyczyna przerwania procesu nie została bezpośrednio potwierdzona. Nie ujęto ich jako ukończonych zadań. Przeniesiono duże pliki robocze z tmpfs na dysk i rozdzielono obciążenia. Połączenie rozpoczęto po osobnym pozytywnym sprawdzeniu gotowości, a następnie potwierdzono poprawne zakończenie startu Compose. Przy białej karcie w kiosku użyto F5. W paczce wydłużono okna kontroli gotowości i oczekiwania startu, sprawdzono je przez `docker compose config -q` i testy. Same pomiary pulpitu wykonano na działających usługach sprzed zmiany tych limitów.

[Wejście głosowe](novnc-start.png) · [Writer](novnc-writer.png) · [Zakończone ODS + PDF](novnc-office.png) · [Drugie polecenie](novnc-stt-audit.png)

W zadaniu dokumentowym uruchomiono prawdziwy terminal PTY, UNO z Calcem i Writerem oraz syntezę mowy. Zadanie audytu otwiera dodatkowy Chromium przez Playwright z włączoną piaskownicą w kontekście offline, porównuje wynik DOM z kwotą wejściową i odczytuje liczbę z obrazu przez Tesseract. Fotografia dowolnego GUI i mikrofon fizyczny nie były danymi testowymi.

CPU oznacza średnie zużycie względem jednego rdzenia, więc wynik powyżej 100% jest możliwy. RAM to najwyższa zaobserwowana próbka `memory.current` kontrolnej grupy kontenera desktop. Próbkowanie w przybliżeniu co sekundę tylko podczas działania wykonawcy. Nie obejmuje osobnego gateway, oprogramowania QEMU, hostowego klienta ani wcześniejszego STT. Odczyty czasu CPU gościa pod emulacją zależą od obciążenia hosta.

| Zadanie i surowy wynik | PTY | Programy | TTS | Maks. RAM | Średnie CPU |
|---|---:|---:|---:|---:|---:|
| [ODS i PDF](docker-office.json) | 26,97 s | 218,07 s UNO | 1,26 s | 681,24 MiB | 170,22% |
| [Suma i OCR](docker-audit.json) | 20,57 s | 681,96 s przeglądarka i OCR | 2,40 s | 679,88 MiB | 179,40% |

**Najdłuższe było przygotowanie drugiej przeglądarki.** Od wejścia w etap WWW do gotowości aplikacji upłynęło 451,99 s. Odczyt Tesseract zajął 12,70 s. Nie wymagał drugiej próby. Podczas testu odczytano w gościu ponad 250 MiB wykorzystanej wymiany. Dlatego do zwykłego obliczania sumy użyj `TOTAL SHOW`. Włączaj OCR, gdy istotna jest niezależna weryfikacja wartości widocznej w GUI.

[Dodatkowe Chromium](novnc-chromium.png) · [Dane w aplikacji](novnc-input.png) · [Pole odczytu](novnc-ocr.png) · [Weryfikacja wyniku](novnc-audit.png) · [Widok historii](novnc-history.png)

Po eksporcie [dziennika sesji](novnc-session.json) z wewnętrznego Chromium działający kontener jeszcze raz odczytał oba archiwa w Downloads. [Kontrola](compose-recheck.json) porównała identyfikatory, kwotę, skrót danych i DSL z dziennikiem oraz sprawdziła komplet plików. Powstały terminal, ODS, ODT, PDF, nagranie i manifest w pierwszej paczce zadania. Druga zawiera terminal, obraz, nagranie i manifest. Archiwa z danymi użytkownika pozostają na pulpicie. Ten ZIP dystrybucyjny zawiera wyniki pomiarów i zrzuty.

## Rozpoznawanie i granice uprawnień

W próbach syntetycznych eSpeak NG wykonano 64 testy dla każdego z dwóch dekoderów. Przeglądarka przyjęła 30/32 dozwolonych nagrań, Vosk natywny 31/32. Oba odrzuciły 32/32 niedozwolonych. Zestaw A służył również do dostrojenia, zestaw B sprawdzono oddzielnie. Trzy fałszywe odmowy dotyczyły wolnego głosu `pl+f3`. To mała próba syntetyczna, bez naturalnych głosów, hałasu i rzeczywistego mikrofonu. Wysoka pewność słów nie gwarantuje wykrycia negacji. [Osobny raport STT i zbiory pomiarów](speech.md) objaśniają filtr przerw. Test szybkości STT utrzymuje model między próbkami. W sesji biurowej przeglądarka kończy proces rozpoznawania po nagraniu, oszczędzając pamięć kosztem kolejnego uruchomienia.

- [Test polityki](policy.json) w Chromium na realnym modelu ONNX z licznikiem wywołań zamiast edytora. Trzy poprawne wykonania i 19 zaplanowanych odmów. Sprawdzono m.in. utratę uprawnień podczas rozpoznawania, zmianę danych przy identycznej sumie, równoległe zlecenie, granice czasu i kwoty oraz rozbieżność frazy z DSL.
- [Regresja](unit.txt) obejmuje 112 testów Pythona, w tym kontrolę po stronie kiosku. Dodatkowo pięć [testów](speech-tests.txt) walidatora mowy.
- [Host bez transmisji RFB](desktop-voice.json) testował rzeczywiste HTTP, Chromium 158, natywny Vosk, PTY, LibreOffice UNO, Playwright, Tesseract i eSpeak NG. Skrypt wprowadził dwie pozycje o łącznej wartości 814 zł. Sprawdził cztery poprawne zlecenia i trzy odmowy bez uruchomienia wykonawcy. Pierwsze zlecenie dokumentowe w tym pomiarze poprzedza próba odmowy, która rozgrzała model ONNX.
- [Wdrożenie](../../../plesk/tests/results.json) sprawdzano lokalnie po HTTP przez PHP, nginx i Apache. Zestaw obejmuje dodatkowo wariant bez dołączonego biura. Nie instalowano projektu w zewnętrznym panelu Plesk, nie testowano jego TLS ani urządzeń mobilnych.

Uruchom `python3 -B light/bench/dev4/summary.py`, żeby sprawdzić spójność zapisanych pomiarów i odtworzyć [zestawienie](summary.json). Skrypt nie wykonuje ponownie zadań. [Instrukcja powtórzenia](REPRODUCE.md) podaje polecenia do rzeczywistych testów.
