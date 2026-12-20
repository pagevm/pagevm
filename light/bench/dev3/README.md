# PageVM 0.17.0-dev.3 · testy i pomiary z 20 grudnia 2026

Próby wykonano w środowisku deweloperskim Linux x86_64. Czasy dotyczą pojedynczych prób w opisanej konfiguracji. Maszyna hosta jest współdzielona. Podczas części prób jednocześnie pracował emulator. Wyniki nie stanowią testu obciążenia ani gwarancji wydajności.

## Co zweryfikowano

- [101 testów](unit.txt) przeszło, w tym 75 testów wykonawcy i aplikacji oraz 26 testów pulpitu. Obejmują m.in. odmowę przy zmianie identyfikatora, blokadę równolegle zlecanych zadań, weryfikację plików, izolację i uprawnienia.
- [PHP, Apache i nginx](../../../plesk/tests/results.json) przeszły po 38 testów z kopią biura i po 32 bez niej, razem 210. Dodatkowo przeszło 8 przypadków weryfikacji integralności. Testy serwerów obejmowały HTTP na pętli zwrotnej. Nie wdrażano domeny, certyfikatu TLS ani komercyjnego panelu Plesk.
- Lokalna sesja Chromium 158.0.8127.0 korzystała z tego samego modelu co kiosk w kontenerze. Chromium na hoście i Chromium w maszynie gościa pracują w różnych środowiskach. Nie testowano macOS, Windows, iOS, Androida, Safari ani Firefoksa.

## Planowanie na urządzeniu

Model [PageVM-DSL-RNN-1](../../slm/README.md) ma 71 248 parametrów. Wagi ważą 285 546 B. Model otrzymuje tekst, stan pamięci i poprzedni symbol. Walidator odrzuca m.in. niedostępne operacje. Pomiar dotyczy całego routera wraz z filtrem i progami. Odmowa `STOP` jest prawidłowa tylko dla zadań spoza zakresu. Czasy dotyczą pojedynczej frazy, bez uruchamiania wykonawcy.

| Próbka | Pierwsze podejście | Po poprawkach na tych samych przykładach | Mediana końcowa | p95 końcowe |
|---|---:|---:|---:|---:|
| [A, 32 frazy](blind.json) | [31/32](router-first.json) | [32/32](router.json) | 0,308 ms | 1,17 ms |
| [B, 24 dalsze frazy](newcases.json) | [22/24](router-new-first.json) | [23/24](router-new.json) | 0,260 ms | 1,07 ms |

Zestawy stworzyli osobni autorzy testów, bez dostępu do danych treningowych przy pisaniu próbek. Nie sprawdzono, czy syntetyczne zdania mają identyczne odpowiedniki w treningu. Zestaw B powstał po korekcie dla A. Suma **55/56** jest wynikiem regresji po dostrojeniu reguł. Nie oznacza takiej skuteczności dla dowolnych wypowiedzi. Wagi były zamrożone. W obu końcowych testach poprawnie odrzucono łącznie 15/15 żądań spoza zakresu. Przy 41 zadaniach wymagających działania otrzymano 40 prawidłowych planów i jedną odmowę. Dodatkowy zestaw **17/17** sprawdza m.in. podmianę danych z tą samą sumą, zmieniony plan, inną sesję, formuły w nazwie, format wyjściowy i żądanie akcji na niewłaściwym silniku.

W A przelew został pierwotnie zinterpretowany jako wyświetlenie sumy. W B prośba o wyjściowy CSV została zinterpretowana jako zapis ODS. W próbie klasyfikacji nie uruchamiano tych planów. Dodano odmowę dla operacji finansowych i nieobsługiwanych formatów. Zobacz też [pomiar po pierwszej poprawce](router-adjusted.json). Fraza „Wstaw tabelę do dokumentu ODT” wciąż skutkuje odmową. Można poprosić „Utwórz dokument ODT”, aby otrzymać nowe zestawienie tekstowe. Wstawianie prawdziwej tabeli do już otwartego dokumentu wymaga innej operacji.

Inicjalizacja w dwóch przebiegach trwała 314 i 455 ms. Mediany obejmują szybkie odmowy. Dla samych fraz oczekujących działania mediana i p95 w A wynosiły 0,335 i 1,17 ms, a w B 0,288 i 7,175 ms. P95 obliczono metodą najbliższej rangi. Przy 18 frazach w B jest to maksimum.

## Local bez serwera i internetu

Pierwszy test zainstalował pięć sprawdzonych składników biura z dołączonej kopii przez PHP CLI. Wyłączył serwer oraz sieć w kontekście Playwright, po czym otworzył nową kartę z Service Workera. Drugi wykonał zwykłą instalację do uruchomienia Writer, zamknął serwer i całą przeglądarkę oraz ponownie otworzył ten sam profil Chromium offline. Instalacja w pierwszym wariancie trwała 2,55 s, w drugim wraz z pierwszym startem edytora 7,33 s. Uruchomienie Writer już bez serwera zajęło 6,77 s i 6,11 s od nawigacji.

| Wynik | Kwota | [Nowa karta](offline.json) | [Po restarcie](restart.json) |
|---|---:|---:|---:|
| ODS i PDF z Writer | 450,00 zł | 1,993 s | 1,932 s |
| DOCX i XLSX | 7,76 zł | 1,124 s | 1,200 s |
| PDF z Calc i ODT | 35,05 zł | 1,040 s | 0,965 s |
| Wyświetlenie sumy | 814,00 zł | 0,090 s | 0,098 s |

Podano czas od kliknięcia **Pokaż plan** przez automatyczne kliknięcie potwierdzenia po komunikat **Zweryfikowano**. Zawiera narzut UI i pierwsze załadowanie modelu przy ODS + PDF. Nie zawiera ręcznego czasu namysłu ani późniejszego pobrania. Po każdym uruchomieniu porównano dziennik z oczekiwanym DSL i kwotą. Test pobrał wszystkie sześć dokumentów i cztery dzienniki w każdym z dwóch przebiegów. Dla dokumentów sprawdził SHA-256, obecność nazwy pierwszej pozycji w XML lub w tekście wydobytym przez `pdftotext`, a dla PDF także część całkowitą kwoty. Aplikacja sama otwiera ponownie wyniki edytowalne i sprawdza wiersze oraz sumy. Dla PDF odczytuje dokument pośredni oraz sprawdza nagłówek PDF. To nie jest porównanie wizualne wszystkich stron. W obu próbach przetrwał niezapisany tekst w aktywnym dokumencie. Nie zaobserwowano żądań aplikacji poza adresem witryny. Osobny [test wykonawcy UNO](uno-only.json) sprawdził także eksport bez routera.

W dodatkowej próbie czystej instalacji w Chromium wystąpił błąd odczytu dużego pliku soffice.wasm przez Response.blob(). PHP zwracał pełny plik z prawidłowym SHA-256. W jednym z dodatkowych profili test nie doczekał się też przycisku instalacji. Zmieniono odczyt na Response.arrayBuffer(), aby uniknąć tworzenia pośredniego obiektu Blob. Po odczycie aplikacja nadal sprawdza długość i SHA-256. Testy zgłaszają teraz także komunikat błędu instalatora. Powyższe czasy i załączone dzienniki pochodzą z udanych powtórzeń już po zmianie. Nie ustalono jednoznacznie pierwotnej przyczyny. Przy niskiej dostępnej pamięci instalacja nadal może się nie udać.

## Wykonawca na hoście

Kliknięcia w kiosku HTTP z Chromium, natywny LibreOffice przez lokalny PyUNO, PTY, Playwright, Tesseract i eSpeak NG. Aplikacje testowane w tle bez transmisji obrazu. Dwa wiersze o wartości 814 zł. Zmierzono czas pracy wykonawcy, bez planowania i odpytywania interfejsu.

| Ścieżka | [Pierwsza próba](desktop-host-first.json) | [Druga próba](desktop-host.json) |
|---|---:|---:|
| Terminal i WAV | 91 ms | 96 ms |
| Terminal, biuro i WAV | 1381 ms | 1474 ms |
| Terminal, Chromium, OCR i WAV | 2294 ms | 1405 ms |
| Wszystkie powyższe etapy | 2655 ms | 2583 ms |

Dodatkowo [próba głosowa poprzedniego przycisku demonstracyjnego](voice-host.json) przeszła w 2,72 s. Używa nagrania WAV z ograniczonym słownikiem i własnej ścieżki Vosk. Nie mierzy skuteczności mikrofonu ani rozpoznawania dowolnego dyktowanego tekstu przez nowy router.

## Docker Compose z noVNC

Wykorzystano Dockera 27.5.1 i Compose 2.26.1 w QEMU TCG, 2 emulowane vCPU, 864 MiB RAM przydzielonego maszynie i 384 MiB swap, bez KVM. Kontener uruchomiono w profilu `--auto` z TigerVNC. Playwright na hoście otworzył widok noVNC. Polecenia wybierano i zatwierdzano kliknięciami przesyłanymi przez sesję RFB. Wynik sprawdzano w interfejsie i w dzienniku kontenera. Liczono pięć pozycji o sumie 1400 zł. Ten sam pulpit obsługiwał kolejne zadania.

W laboratorium użyto istniejącego obrazu bazowego i dodatkowego dysku tylko do odczytu z zależnościami, w tym ORT, Playwright i UNO. Ścieżki tych bibliotek w konfiguracji testowej różniły się od standardowego Dockerfile. Nie wykonano czystej budowy z publicznych rejestrów. Planowanie w gościu miało tę samą wersję modelu i poprzedzało ostatnią korektę filtra formatów. Wszystkie użyte polecenia sprawdzono także po korekcie na hoście. Pomiary emulatora pokazują koszt testu funkcjonalnego w małej maszynie z emulacją CPU. Nie można z nich wyznaczyć narzutu noVNC na fizycznym komputerze.

| Zlecenie | Plan z ekranu | Wykonanie | RAM maks. | CPU średnie |
|---|---:|---:|---:|---:|
| [ODS i PDF](docker-documents.json) | 14,143 s | 182,208 s | 606,84 MiB | 163,52% |
| [Podlicz kwoty](docker-total.json) | 3,074 s | 16,046 s | 451,98 MiB | 174,80% |
| [Sprawdź sumę przez OCR](docker-audit.json) | 0,378 s | 429,902 s | 606,79 MiB | 179,88% |

Pomiary planu spisano z okna potwierdzenia. Pierwsza próba obejmuje załadowanie modelu. Czas wykonania pochodzi z dziennika zadania. Nie zawiera startu systemu, akceptacji przez operatora i opóźnienia transmisji obrazu. RAM oznacza maksimum próbek `memory.current` z cgroup kontenera pulpitu. Obejmuje także strony plikowe. CPU pochodzi z przyrostu `usage_usec`. Jedno w pełni obciążone wirtualne jądro to 100%. Próbkowanie co około sekundę może pominąć chwilowe skoki. Nie obejmuje klienta noVNC, kontenera bramy ani procesu QEMU.

- Dokumenty zajęły 161,64 s w samym UNO. Natywny Calc ponownie odczytał wynik formuły `=SUM(B2:B6)`, Writer sprawdził treść, wykonawca sprawdził nagłówek PDF i utworzył WAV.
- W ścieżce OCR terminal potwierdził 140 000 groszy. Widoczny Chromium 156.0.8078.79 potrzebował 259,84 s do gotowości. Tesseract odczytał prawidłową kwotę za pierwszym razem w 13,71 s. Etap WWW łącznie z przeglądarką, interakcjami i OCR trwał 416,24 s. Pozostały czas przypada m.in. na terminal i eSpeak NG.
- [Ponowna kontrola trzech archiwów](compose-recheck.json) odbyła się wewnątrz kontenera po zakończeniu wszystkich trzech zadań. Sprawdzono spójność ZIP z dziennikiem, skróty, CRC, długości nagrań, treść XML dokumentów biurowych oraz sygnatury PNG i PDF. Wcześniejsza próba skryptu kontrolnego objęła również niedokończone zadanie i zakończyła się błędem odczytu pola `verified`. Skrypt wybiera teraz tylko zadania, dla których powstał ZIP.

Praktycznie warto liczyć po stronie przeglądarki, jeśli wystarcza suma lub dokument. Gdy potrzebne jest potwierdzenie wyglądu interfejsu, OCR wnosi dodatkowy sygnał niezależny od DOM. Gdy potrzebny jest sam wynik formuły, łatwiej sprawdzić go bezpośrednio przez UNO. Najwięcej czasu w próbie OCR zajęło uruchomienie drugiej przeglądarki w emulatorze. W kolejnym pomiarze warto porównać osobne procesy z nowym kontekstem w już działającym Chromium na tym samym natywnym sprzęcie.

## Jak odtworzyć testy

Polecenia startują z katalogu `pagevm`. Zacznij od weryfikacji wydania. Skrypty pomiarowe aktualizują odpowiednie pliki JSON, więc uruchamiaj je w kopii. `summary.py` sprawdza spójność zapisanych pomiarów bez otwierania przeglądarki.

```sh
php -n bin/verify.php --all
python3 -B light/bench/dev3/summary.py
python3 -B plesk/tests/check_integrity.py
python3 -m venv .venv
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python -B light/bench/dev3/router_check.py
.venv/bin/python -B light/bench/dev3/router_check.py --new
.venv/bin/python -B light/bench/dev3/offline.py
.venv/bin/python -B light/bench/dev3/offline.py --restart
```

Potrzebujesz Linuksa ze wsparciem sandboxa Chromium, PHP CLI, `pdftotext` z Popplera i wolnego miejsca w katalogu tymczasowym. Możesz wskazać binarkę w `PAGEVM_CHROMIUM`. Uruchamiaj testy bez uprawnień roota. Oba warianty offline używają jednorazowego profilu. W kontrolowanym kontekście Playwright sieć jest wyłączona i PHP zatrzymane. System operacyjny hosta nie był fizycznie odłączony.

Na przygotowanym hoście z natywnymi zależnościami [wykonawcy](../../runner/README.md) uruchom `.venv/bin/python -B light/bench/dev3/desktop_check.py`. Test głosowy to `.venv/bin/python -B light/bench/dev2/kiosk_check.py`. W środowisku testowym użyto lokalnego PyUNO, osobnego interpretera dla UNO i eSpeak NG, Tesseract oraz Chromium. Do nagrania potrzebne są również Vosk i polski model.

Aby powtórzyć próbę przez noVNC, uruchom `sh Tiger.sh --auto` na świeżym stanowisku z Dockerem. Pozostaw pięć domyślnych pozycji, a następnie wykonaj kolejno trzy zlecenia z tabeli, każde przez **Pokaż plan** i **Zatwierdź i wykonaj**. Przy pierwszym użyj „Zapisz arkusz ODS, potem utwórz dokument PDF”. Dla pozostałych są skróty **Suma** i **OCR**. Zawsze czekaj na **Zweryfikowano**. Na końcu sprawdź trzy najnowsze archiwa.

```sh
docker compose -f light/desktop/compose.yaml exec -T desktop python3 -B - 3 < light/bench/dev3/compose_check.py
sh Tiger.sh odbierz
sh Tiger.sh stop
```

Kontrola archiwów nie generuje nowej pracy. Do pomiaru innej maszyny użyj własnych czasów i zachowaj dane o sprzęcie. Polecenie `odbierz` kopiuje także inne zakończone pobrania z pulpitu do lokalnego katalogu `out`. Nie publikuj go bez sprawdzenia zawartości.

Testy regresji kodu były uruchomione następującymi poleceniami w przygotowanym środowisku z bibliotekami Python.

```sh
(cd light && python3 -B -m unittest -v test_portable test_connectors test_compact runner.test_executor runner.test_voice runner.test_office_uno runner.test_web_ocr runner.test_tui runner.test_dsl)
(cd light/desktop && python3 -B -m unittest -v test_isolation test_netproxy test_desktop)
```
