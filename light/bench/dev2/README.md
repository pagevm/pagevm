# Co działa w PageVM Light 0.17.0-dev.2

20 grudnia 2026 · środowisko deweloperskie · Linux x86_64

**Jeżeli potrzebujesz tylko edytować i eksportować dokument, najlżejszy wariant z pakietem biurowym to PageVM Local po przygotowaniu pamięci offline.** Do automatyzacji terminala, porównania kwot przez OCR i kontroli dokumentów użyj wykonawcy. Jeśli dokumenty mają powstać bez udziału przeglądarki, wybierz `documents`.

## Publiczny adres i Local

[Wyniki publicznych zapytań HTTP](public.json) dotyczą domeny w dniu testu. Oba adresy [bez ukośnika](https://pagevm.com/local) i [z ukośnikiem](https://pagevm.com/local/) zwróciły 404. Na stronie głównej odpowiedziała strona domyślna hostingu. Nie publikowano nowej wersji. Testy pozytywne przeprowadzono na `127.0.0.1`.

Lokalny Writer i Calc korzystają z ZetaOffice i JavaScript UNO. Test obejmował przygotowanie instalacji, zatrzymanie serwera HTTP, ustawienie kontekstu Chromium w tryb offline, otwarcie nowej karty w tym samym profilu i potwierdzenie, że stronę obsłużył Service Worker. Po wpisaniu danych z klawiatury sprawdzono dokumenty i eksport w formatach ODT, DOCX, PDF oraz ODS, XLSX, PDF. Ponownie otwarto DOCX i XLSX oraz sprawdzono ich treść. Nie badano skomplikowanych dokumentów, wtyczek czy identyczności układu przy zmianie fontów.

| Źródło i próba | Przygotowanie | Start Writer offline | Przejście do Calc offline |
|---|---:|---:|---:|
| [Publiczne CDN](../../../local/benchmark-cdn.json) | 12,272 s | 5,875 s | 1,115 s |
| [Własna kopia lokalna](../../../local/benchmark-mirror.json) | 3,259 s | 5,476 s | 0,468 s |

Po jednym udanym przebiegu na wariant w Chromium 158.0.8127.0. Drugi edytor korzystał z załadowanego już silnika. [Osobne karty](../../../local/benchmark-separate-tabs.json) wymagały ponownej inicjalizacji. W dwóch wcześniejszych próbach pod presją pamięci wystąpiły awarie. Nie znamy gwarantowanego minimum RAM. Nie zweryfikowano Firefoksa, Safari, fizycznych telefonów ani startu po restarcie urządzenia. Instalacja testowego Firefoksa napotkała HTTP 403. W laboratorium wykorzystano zaufany certyfikat serwera pośredniczącego w tymczasowym profilu przeglądarki do testu CDN.

[Niezależny pomiar transferu](../../../local/cdn.json) przez curl dał 52 563 666 B na łączu i 262 304 353 B danych silnika. Zostaw dodatkowe miejsce na profil i dokumenty. [Pierwszy pomiar](../../../local/cdn-first.json) trafił na HTTP 503 dla biblioteki ZetaJS. Powtórzenie powiodło się. Manifest zawiera rozmiar i skrót każdego pliku. Zmiana zawartości CDN pod dotychczasowym URL może zablokować pierwsze pobranie. Do powtarzalnych wdrożeń zachowaj sprawdzoną kopię silnika. [Instrukcja PWA i Plesk](../../../local/README.md).

## Zadania na hoście bez Dockera

[Pięć rzeczywistych uruchomień](host.json) wykonano w nowych procesach i pustych katalogach wyników. Każde miało inne dane. Czas CLI obejmuje start Pythona i wykonanie. Niezależna kontrola plików po powrocie z CLI jest poza czasem. Python 3.12.16, Chromium 158, Tesseract 5.5, LibreOffice w wersji deweloperskiej 26.8 w trybie LibreOfficeKit z lokalnym obiektem UNO, bez ekranu. PyUNO korzystał z osobnego interpretera systemowego. Dla każdej próby zweryfikowano oczekiwaną kwotę, listę plików i skróty. W stosownych wariantach sprawdzono nagranie PCM, OCR, formułę SUM, treść XML dokumentu oraz kwotę po ekstrakcji tekstu z PDF.

| Plan | Suma | Czas CLI | Wynik |
|---|---:|---:|---|
| report z WAV | 450,00 zł | 3,172 s | OK |
| report z WAV | 483,33 zł | 2,688 s | OK |
| report z WAV | 2563,03 zł | 2,441 s | OK |
| audit | 141,05 zł | 1,000 s | OK |
| documents | 90,32 zł | 1,374 s | OK |

Mediana trzech pełnych raportów wyniosła **2,688 s**. Mediany etapów wyniosły 525 ms dla rozpoznania mowy, 33 ms dla PTY, 900 ms dla przeglądarki wraz z OCR, 914 ms dla UNO i 10 ms dla syntezy. Każda mediana jest liczona osobno. Przy takiej liczbie prób nie szacujemy p95 ani gwarantowanego czasu odpowiedzi.

## Docker Compose i noVNC

Gość QEMU TCG z dwoma emulowanymi CPU x86_64, bez KVM. Docker Engine 27.5.1 i Compose 2.26.1. Na pulpicie działał TigerVNC z Chromium 156.0.8078.79, obraz przez RFB i noVNC odbierało zewnętrzne Chromium. Wykonawca korzystał z widocznych okien Chromium, Calc i Writer oraz prywatnego kanału UNO pipe do LibreOffice 25.2.3. Testy wywołano z CLI. Połączenie noVNC służyło do obserwacji pulpitu i sprawdzenia interfejsu. Sterowanie aplikacjami odbywało się bezpośrednio przez adaptery.

| Przebieg | Kwota | Czas wykonawcy | Średnio MiB | Maks. w próbkach MiB | CPU przy 100% na rdzeń |
|---|---:|---:|---:|---:|---:|
| [report z WAV](docker.json) | 450,00 zł | 249,824 s | 653,65 | 738,57 | 159,11% |
| [documents](docker-documents.json) | 90,32 zł | 90,643 s | 560,51 | 641,09 | 145,92% |
| [audit](docker-audit.json) | 141,05 zł | 177,839 s | 577,52 | 649,87 | 172,78% |

Próby opisują zachowanie w emulatorze. Na podstawie tych danych nie da się wyznaczyć narzutu natywnego Dockera. Wykonanie mierzymy od walidacji wejścia po utworzenie i kontrolę produktów, przed pakowaniem. Pomiary wykluczają budowę obrazu i rozruch usług. Liczniki cgroup v2 obejmują cały kontener desktop podczas zadania. Odczyty `memory.current` planowano co sekundę. Obejmują pamięć podręczną plików, pomijają swap, bramkę, emulator i przeglądarkę odbiorcy. CPU obliczono ze zmiany `usage_usec` w czasie. Maksimum z próbek może być niższe od rzeczywistego szczytu.

W pełnym zadaniu Vosk potrzebował 29,792 s, PTY 7,157 s, Chromium z OCR 158,522 s, UNO 52,899 s, TTS 0,360 s. Sam start i przygotowanie strony w Chromium trwały 102,306 s, a odczyt cyfr 3,670 s. Największą oszczędność przy zadaniach biurowych daje pominięcie drugiego Chromium, jeżeli weryfikacja wizualna jest zbędna. W próbie pełnej polecenie skopiowało archiwum o rozmiarze 163 873 B z woluminu do katalogu wynikowego hosta Compose. Porównanie bajtowe, kontrola CRC i SHA-256 sześciu plików zakończyły się powodzeniem. W panelu po załadowaniu widoczny był wynik 450 zł. W trakcie powolnego rozruchu kiosku po wyjściu z Writer widoczny był chwilowo biały ekran. Po odświeżeniu i załadowaniu strony dostępny był panel. W wydaniu dodano też wskaźnik oczekiwania na pierwszy obraz. Sprawdzono go na syntetycznym RFB z przejściem z białej klatki do kolorowej.

**Zakres środowiska.** Uruchomiono istniejący obraz laboratoryjny `pagevm-tiger:runtime` z dodatkowymi zależnościami zamontowanymi do odczytu. W tej bazie skorygowano właściciela pustego woluminu laboratoryjnego do UID 10001. Użyto nośnika z python3-uno, Playwright 1.62, Node, eSpeak NG, Tesseract i Vosk PL. W Compose ustawiono ścieżki do nich oraz dłuższe limity na pracę pod emulacją, 360 s dla Playwright i UNO. Te limity 360 s są teraz domyślne w Compose. Przy uruchomieniu bezpośrednio na hoście domyślne wartości wynoszą odpowiednio 45 s i 90 s. Pełny przebieg korzystał z 1000 MiB RAM gościa i 384 MiB swap, wariant dokumentowy z 900 i 384 MiB, a audyt z 900 i 256 MiB. W powtórzonym audycie OCR odczytał 141,05 zł za pierwszym razem. Potwierdzono sumy kontrolne plików i zgodność archiwum z kontenerem. Pomiędzy próbami dodano zwolnienie modelu głosu po rozpoznaniu i rozpoznawanie przerwanej sesji w panelu. Kod po zmianach sprawdzono również na hoście.

Nie potwierdzono budowy całego Dockerfile od zera z rejestrów publicznych. Zweryfikowano katalog PyPI dla wersji Playwright i Vosk, pobieranie oryginalnego modelu PL przez `install_model.py`, sumę kontrolną oraz zgodność rozpakowanych danych z badanym modelem. Sprawdzono składnię trzech wariantów Compose. Próby zakończone przedwcześnie pozostają częścią oceny stabilności. Pierwszą próbę pełną, dodatkową próbę dokumentów oraz pierwszą osobną próbę audytu przerwało zakończenie QEMU z kodem 137. Środowisko było obciążone, przy audycie `/tmp` osiągnęło 100%. Kod 137 sam w sobie nie rozstrzyga przyczyny.

## Kontrole szczegółowe

| Sprawdzenie | Wynik |
|---|---|
| [Testy automatyczne](unit.txt) | 69 testów aplikacji i wykonawcy oraz 26 testów pulpitu. W tym przerwanie po rozbieżności OCR, braku pliku lub niesprawdzonym UNO, blokada równoległego zadania i stan po przerwaniu procesu |
| [Przycisk w panelu](kiosk.json) | Kliknięcia Playwright, potwierdzenie, lokalny HTTP, cały plan na 450 zł, weryfikacja wynikowego ZIP. Osobny test na hoście |
| [Regresja strony](smoke.json) | 22 kontrole w Chromium, w tym 390 px, lokalny HTML, most i wymiana danych z osadzoną aplikacją |
| [Dwa klienty noVNC](browser-tests.txt) | Dodatkowy test ze sztuczną ramką RFB oraz odbiór i sprawdzenie strumienia ZIP dla dwóch wariantów na hoście |
| [Terminal](tui.json) | 11 pomiarów po rozgrzewce, mediana 57,662 ms |
| [OCR](web-ocr.json) | 5 z 5 kwot, mediana OCR 70,833 ms. Dotyczy cyfr w przygotowanym wycinku arkusza |
| [LibreOffice](uno.json) | 3 przebiegi lokalne, mediana 769,9 ms |
| [VUI](voice.json) | 12 z 12 syntetycznych próbek rozpoznanych w gramatyce, 6 z 6 kontrolnych odrzuconych. Mediana po rozgrzaniu 26,81 ms STT i 5,8 ms TTS. Nie testowano mikrofonu ani głosu użytkownika |

## Powtórzenie pomiarów

Zacznij w katalogu `pagevm`. Po rozpakowaniu, przed modyfikacją raportów, wykonaj `sha256sum -c SHA256SUMS`. Przebiegi zapisują dane na woluminie i w `out/`. Na swoim komputerze możesz porównać trzy scenariusze w tej samej sesji. Poniższe polecenia wymagają Pythona 3.10+ na hoście do zebrania i niezależnej kontroli wyników.

```sh
sh Tiger.sh --auto
python3 light/bench/dev2/compose_bench.py --repeat 3
sh Tiger.sh stop
```

Skrypt wypisze ścieżkę nowego pliku `out/compose-test-…/benchmark.json` i mediany czasów CLI z transferem. Każda próbka zawiera też czas wewnętrzny i dane cgroup, jeżeli dostępne. W laboratorium uruchomiono poszczególne scenariusze poleceniami `zadanie`. Kontroler archiwów testowano dodatkowo na hoście. Całej pętli z trzema powtórzeniami w Dockerze nie wykonywano.

Po przygotowaniu [zależności hosta](../../runner/README.md) wykonaj poniższe polecenia w kopii katalogu, bo skrypty zapisują nowe wyniki pod nazwami raportów źródłowych.

```sh
python3 -B light/bench/dev2/run.py
python3 -B light/bench/dev2/kiosk_check.py
python3 -B light/runner/test_web_ocr.py --bench
python3 -B light/runner/test_voice.py --benchmark
python3 -B light/runner/test_office_uno.py --bench
python3 -B light/runner/test_tui.py --benchmark
python3 -B light/bench/verify_ui.py
(cd light && python3 -B -m unittest -q test_portable test_connectors test_compact runner.test_executor runner.test_voice runner.test_office_uno runner.test_web_ocr runner.test_tui)
(cd light/desktop && python3 -B -m unittest -q test_isolation test_netproxy test_desktop)
```

Na wynik wpływają obciążenie i wersje oprogramowania. Przed porównaniem wydajności na własnym sprzęcie zanotuj wersje, dostępny RAM, typ procesora, rodzaj wirtualizacji i rozdzielczość. Nie łącz pomiarów z natywnego hosta i emulatora w jedną średnią.
