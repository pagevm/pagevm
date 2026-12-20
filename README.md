# PageVM Local + Plesk · 0.17.0

Po rozpakowaniu przejdź do katalogu `pagevm` z folderami `bin`, `plesk`, `local` i `light`. Wybierz jeden z dwóch trybów. Oba obsługują wykonanie całego zlecenia bez zatwierdzania kolejnych planów w ramach uprawnień sesji.

## Local z głosem, Writerem i Calcem w przeglądarce

Na komputerze z PHP CLI 8.1+ uruchom serwer testowy.

```sh
php -S 127.0.0.1:8080 -t plesk/httpdocs plesk/bin/router.php
```

1. Wejdź na [PageVM Local](http://127.0.0.1:8080/local/) w Chromium. Wybierz **Zainstaluj z pakietu**. Poczekaj na Writer. Model ONNX, biblioteki, model polskiej mowy i ZetaOffice WebAssembly są w ZIP. Przeglądarka potrzebuje miejsca na dodatkową kopię danych witryny.
2. Kliknij **Zleć zadanie**. Pozostaw próbkę lub wklej dwie kolumny CSV z nagłówkiem `Pozycja;Kwota` i wierszami np. `Kabel;2,40` oraz `Gniazdo;17,60`. Automat czyta tę tabelę. Nie odczytuje otwartego dokumentu.
3. Kliknij **Nadaj uprawnienia**. Zaznacz tworzenie dokumentów i wykonywanie rozpoznanych poleceń głosowych. Dostosuj liczbę zadań, czas, maksymalną liczbę wierszy i sumę tabeli w PLN. Domyślne wartości to 6 zadań w 30 minut, do 100 wierszy i 5000 zł na zadanie. Kliknij **Włącz autonomię**.
4. Kliknij **ODS + PDF**. To próbka nagrania faktycznie przekazywana do rozpoznawania mowy. Po rozpoznaniu sprawdź transkrypcję, wynik weryfikacji i pobierz pliki. **Odmowa** demonstruje zablokowanie niedozwolonego nagrania.
5. Użyj **Nagraj polecenie**, zezwól przeglądarce na dostęp do mikrofonu, wypowiedz dokładnie jedną z poniższych fraz i zakończ nagranie. Możesz też wybrać **Wczytaj WAV** lub wpisać „Zapisz arkusz ODS, potem utwórz dokument PDF”. Dziennik sesji możesz pobrać w JSON. Zapisz potrzebne wyniki przed zamknięciem karty.
6. Zakończ przyciskiem **Wyłącz autonomię**. Po udanej instalacji możesz zatrzymać PHP i ponownie otworzyć ten sam adres offline w tym samym profilu. Odświeżenie rozpoczyna nową sesję ręczną. Po wyczyszczeniu danych witryny powtórz instalację.

| Wypowiedz od początku do końca | Tryb | Oczekiwany efekt |
|---|---|---|
| komputer zapisz arkusz i przygotuj dokument koniec | oba | arkusz ODS i dokument PDF |
| komputer przygotuj dokument i tabelę dla biura koniec | Local | DOCX i XLSX |
| komputer policz sumę i sprawdź ekran koniec | pulpit | suma z terminala i odczyt OCR w Chromium |
| komputer policz sumę koniec | oba | obliczenie sumy |

### Granice automatyzacji

Polski Vosk rozpoznaje zamknięty słownik. Model ONNX wybiera kroki DSL z dozwolonego katalogu. Dla głosu kroki muszą dodatkowo odpowiadać frazie. Odrzucenie, przekroczenie limitu lub brak obsługi nie przełącza zadania na zewnętrzne API. Przycisk wyłączenia blokuje nowe operacje. Rozpoczęty proces może dokończyć pracę. Nie ma cofania zapisanych plików. Tryb ręczny z podglądem planu pozostaje dostępny.

Używaj zaufanych nagrań. Rozpoznawanie nie identyfikuje mówcy. Kto ma dostęp do odblokowanej sesji, może skorzystać z jej uprawnień. Zasady obowiązują wykonawcę zadań, nie ograniczają osoby kontrolującej cały pulpit. Model nie otrzymuje swobodnego dostępu do powłoki ani prawa wysyłania plików. Nie ma stałego nasłuchu.

### Plesk

Sprawdź paczkę przez `php bin/verify.php --all`. Publicznym katalogiem dedykowanej domeny HTTPS jest wyłącznie `pagevm/plesk/httpdocs` wraz z plikiem `.htaccess`. Przy nginx zastosuj [instrukcję dla odpowiedniego trybu serwera](plesk/README.md). Nie publikuj całego archiwum. Weryfikator i serwer testowy działają bez PDO i SQLite.

[Benchmark głosu i autonomii](light/bench/dev4/README.md) · [Model i DSL](light/slm/README.md) · [Wdrożenie Plesk](plesk/README.md) · [Komponenty](local/notices.txt) · [Dokumentacja](docs/README.md) · [Katalog błędów](errors/README.md)

## Pulpit z własnym Chromium, noVNC i natywnym LibreOffice

```sh
PAGEVM_INTERNET=0 sh Tiger.sh --auto
```

Wymaga Dockera z Compose v2 na maszynie wykonawczej. Obrazy nie wchodzą w skład ZIP. Pierwsze budowanie wymaga pobrania zależności. Zmienna wyłącza dostęp do internetu w działającej sesji pulpitu. Otwórz prywatny link wypisany przez skrypt. W panelu **Zleć zadanie** nadaj uprawnienia do dokumentów, OCR oraz głosu. Wypróbuj **ODS + PDF**, następnie **Suma + OCR**. Ten tryb obsługuje nagrania WAV dostępne wewnątrz pulpitu i próbki. Mikrofon urządzenia klienckiego nie jest przekazywany przez noVNC. Odbierz wyniki z `Downloads` na pulpicie. Zatrzymaj sesję przez `sh Tiger.sh stop`.

**Podejrzyj przykładowy wynik od razu.** W folderze `light/examples/wynik/` znajdziesz [PDF](light/examples/wynik/report.pdf), [arkusz Calc](light/examples/wynik/ledger.ods), [dokument Writer](light/examples/wynik/report.odt), [nagranie](light/examples/wynik/result.wav), [obraz kwoty](light/examples/wynik/total.png), [terminal](light/examples/wynik/terminal.txt) i [dziennik wykonawcy](light/examples/wynik/result.json). To odrębny przebieg na hoście dla przykładowych 450 zł. Możesz otworzyć ODT i ODS w PageVM Local.

## Chcę wykonać całe zadanie i widzieć pulpit

```sh
sh Tiger.sh --demo
```

Pierwsze uruchomienie wymaga Dockera z Compose v2, powłoki POSIX i internetu do budowy obrazu. Docelową platformą jest Linux x86_64. Po przygotowaniu pulpitu skrypt otworzy noVNC lub wypisze prywatny adres. Zachowaj go dla siebie. Podczas pracy pozwól wykonawcy samodzielnie obsłużyć okna. W środowisku bez akceleracji sprzętowej ładowanie może potrwać kilka minut.

Przykład korzysta z nagrania „uruchom raport” oraz `light/examples/projekt.csv`. Terminal i arkusz sprawdzą **450,00 zł**. Tesseract odczyta kwotę z ekranu. LibreOffice utworzy arkusz, dokument i PDF. Głos eSpeak NG odczyta wynik do WAV. Pliki oraz dziennik otrzymasz w `out/zadanie-…/raport.zip`. Pulpit pozostanie dostępny. Zapisz swoją pracę i zakończ sesję przez `sh Tiger.sh stop`. Zapisane pliki zostaną w woluminie Dockera.

Chcesz zacząć od własnego arkusza? Uruchom `sh Tiger.sh --auto`, zaimportuj CSV i użyj sekcji **Zleć zadanie**. Wbudowany arkusz startowy zawiera pięć pozycji o sumie 1400 zł. Jest niezależny od trzywierszowych danych demonstracyjnych z CLI. W uruchomionej sesji możesz użyć `sh Tiger.sh zadanie moja-wycena.csv documents`.

[Instrukcja wykonawcy i ograniczenia](light/runner/README.md) · [Wyniki oraz metodologia](light/bench/dev4/README.md) · [Wymagania pulpitu](light/desktop/README.md)

## Chcę pisać i liczyć bez Dockera

```sh
python3 pagevm local
```

Python 3.10+ uruchamia lokalny serwer. Otwórz [biuro w przeglądarce](http://127.0.0.1:8778/local/) i wybierz **Zainstaluj z pakietu**. Po instalacji zachowaj zakładkę z końcowym ukośnikiem i ten sam profil przeglądarki. Edycja działa w ZetaOffice, odmianie LibreOffice dla WebAssembly. Po instalacji możesz zatrzymać serwer i odłączyć sieć. **Pobierz kopię** przed zmianą dokumentu. Usunięcie pamięci witryny wymaga ponownego przygotowania silnika.

Pięć plików silnika w paczce zajmuje 262 MB po rozpakowaniu. Przeglądarka przechowuje także własną kopię w danych witryny. Tryb przeglądarkowy udostępnia Writer i Calc. Pełny wykonawca PTY, OCR, Playwright i natywny UNO wymaga lokalnego środowiska lub kontenera. Sprawdzono Chromium pod Linuksem. [Instalacja offline, kopia silnika i Plesk](local/README.md)

## Chcę otworzyć pojedynczy plik bez żadnej instalacji

Otwórz `PageVM.html`. Wybierz **Uruchom raport**. W tym wariancie arkusz, wykres i notatnik są napisane w JavaScripcie. Nie ma tu LibreOffice. Nie potrzebujesz konta, serwera, Pythona ani sieci.

Light można przenosić na pendrivie. Jeśli korzystasz z portalu PHP, v86 lub kompletnego środowiska offline z wydania 0.16, zachowaj je w osobnym katalogu. Zobacz [różnice API](light/API-DEV4.md) i [kompresję poprzedniej wersji](light/COMPACT.md).

## Pozostałe polecenia

| Zastosowanie | Jak zacząć | Wymagania |
|---|---|---|
| Samodzielna pracownia | Otwórz `PageVM.html` | Nowoczesna przeglądarka, Web Crypto przy imporcie |
| Powłoka i dostęp z innych programów | `./pagevm` | Python 3.10+ na komputerze i otwarta karta uruchomiona przez CLI |
| Przeniesienie własnej pracowni | `./pagevm bundle light/examples/projekt.csv light/examples/wycena.html -o Projekt.html` | Python do przygotowania, na drugim urządzeniu otwierasz sam plik HTML |
| Pulpit z przeglądarką i pakietem biurowym | `sh Tiger.sh --office` | Docker z Compose v2, powłoka POSIX, dostęp do rejestrów przy pierwszym budowaniu |

W Linuksie lub macOS zamiast `./pagevm` możesz użyć `python3 pagevm`. Jeśli rozpakowywanie usunęło prawa wykonywania, to wystarczy. Dla Windows z Pythonem użyj `py -3 pagevm`. Do obsługi pulpitu z Windows potrzebna jest np. powłoka WSL z dostępem do Dockera w trybie kontenerów linuksowych. Testy wykonano na Linux x86_64. Pozostałe platformy wymagają weryfikacji.

## Scenariusz do powtórzenia w 2 minuty

1. Kliknij **Importuj**, wybierz `light/examples/projekt.csv`, potem **Zastąp dane arkusza**. Arkusz zawiera obudowę, sterownik i zasilanie.
2. Wpisz `Otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik.` Możesz też wpisać `raport` albo w terminalu `sum; plot; note`. Raport obejmuje 450 zł i 3 pozycje.
3. Aby wypróbować głos, wybierz **Głos wył.** w celu włączenia odczytu. Kliknij mikrofon, wybierz rozpoznawanie lokalne albo usługę przeglądarki, powiedz „uruchom raport”, sprawdź transkrypcję i zatwierdź Enterem. STT zależy od uprawnień, dostępności silnika i pakietów językowych. Usługa przeglądarki może przekazać nagranie poza urządzenie. TTS używa wyłącznie lokalnego polskiego głosu. Przy jego braku wynik pozostaje w tekście. Mikrofon i dźwięk nie przechodzą przez RFB.
4. Wybierz **Aplikacje** i dodaj minutnik lub czytnik. Katalog aktywuje wbudowane moduły. Wybierz **Importuj** i plik `light/examples/wycena.html` lub odpowiadający mu `.pageapp.json`. Kliknij **Uruchom HTML**, a następnie **Przekaż tylko sumę**. Dla 10% rezerwy dostaniesz 495 zł, dla 20% dostaniesz 540 zł.
5. Wróć do notatnika. **Eksportuj** pozwala zapisać TXT z notatką, dane CSV, pakiet arkusza lub przykład planu. Kliknięcie **Eksportuj** w widoku własnego pliku zapisuje ten plik jako pakiet. Pamięć lokalna zależy od przeglądarki, ścieżki i limitu miejsca. Sprawdź komunikat na dole. Kopię ważnych danych przechowuj osobno.

## Automatyzacja z terminala

W rozpakowanym katalogu uruchom `./pagevm` i zostaw proces włączony. Jeśli karta nie otworzyła się automatycznie, skopiuj pełny prywatny adres z terminala. Poczekaj na **CLI połączone**. W drugim terminalu, w tym samym katalogu, wykonaj poniższe polecenia. Wybieraj nowe nazwy plików wynikowych.

```sh
./pagevm status
./pagevm install timer
./pagevm install light/examples/wycena.html
./pagevm say "otwórz terminal"
./pagevm run light/examples/raport.plan.json
./pagevm report raport.fodt
```

Wynik zależy od bieżącego arkusza. Jeśli wcześniej używałeś pliku HTML, zaimportuj CSV ponownie w karcie obsługiwanej przez CLI. Możesz też wykonać `./pagevm install light/examples/projekt.csv` i kliknąć **Zastąp dane arkusza**. W trybie interaktywnym `./pagevm shell` kończy się przez `exit`. Serwer wyłącza się przez Ctrl+C. Własny port podaj przed akcją, np. `./pagevm --port 8890 status`.

### Edytowalny dokument i PDF

`./pagevm report raport.fodt` działa z samym Pythonem. Polecenia `./pagevm report raport.odt` i `./pagevm report raport.pdf` wywołują lokalny LibreOffice dostępny jako `soffice` lub `libreoffice` w PATH, z tymczasowym profilem. W każdym przypadku materiałem są zatwierdzone wiersze z aktywnego arkusza i suma. Nie są dołączane osobiste notatki. Wygenerowany FODT można wczytać do osobnego pulpitu poleceniem `sh Tiger.sh wgraj raport.fodt`. Następnie w Writerze otwórz `/home/pagevm/Wejscie/raport.fodt`.

### Własna aplikacja z komputera

```sh
./pagevm pack light/examples/wycena.html --name "Kalkulator" -o Kalkulator.pageapp.json
./pagevm inspect Kalkulator.pageapp.json
./pagevm bundle light/examples/projekt.csv Kalkulator.pageapp.json -o Projekt.html
```

Przenieś tylko `Projekt.html`. Przy pierwszym otwarciu ładuje pierwszy poprawnie sformatowany arkusz, jeśli pierwszy CSV spełnia wymagania. W przeciwnym razie plik czeka w katalogu. Przy kolejnych uruchomieniach pierwszeństwo ma zapis lokalny. Plik zawiera stan początkowy, bez późniejszych zmian. Zapisany lokalnie arkusz wyeksportuj przed kolejnym przeniesieniem. Przyjmowane jest 1–16 elementów do 2 MiB łącznie po zakodowaniu jako pakiety. Zawartość jest jawna. Nie wpisuj haseł ani tokenów. Obce pliki HTML mogą wykonywać kod. Otwieraj wyłącznie pliki od zaufanych autorów.

[Format i zasady importu](light/PORTABLE.md) obejmują pojedynczy HTML z osadzonymi skryptami i stylami, TXT, MD, CSV i skróty HTTPS. Import skrótu nie kopiuje serwisu ani jego sesji. Z EXE, MSI, APK, aplikacji macOS, AppImage i pakietów dystrybucji przenieś dokumenty lub zgodny wariant WWW. Nie ma konwertera dowolnego programu na aplikację przeglądarkową.

## Pulpit na żądanie

`sh Tiger.sh` uruchamia profil przeglądarkowy. Wariant `sh Tiger.sh --office` dodaje Writer i Calc. Przy zmianie wariantu zapisz dokumenty i wykonaj `sh Tiger.sh stop`. Link wypisany przez skrypt daje dostęp do pulpitu. Trzymaj go dla siebie. Profile i zapisane pliki zostają w nazwanym woluminie. Dostępne są `sh Tiger.sh sprawdz`, `sh Tiger.sh benchmark home`, `sh Tiger.sh wgraj dokument.odt`, `sh Tiger.sh odbierz`. [Pełna instrukcja i wymagania](light/desktop/README.md).

Pulpit używa odrębnego profilu, portu i tożsamości sesji. Lokalny most HTTP aplikacji nie steruje kartą w Dockerze. W kiosku działają lokalne komendy z pola tekstowego, w tym `otwórz Writer` i `otwórz przeglądarkę`, jeśli dany moduł jest dostępny. Gdy wyświetlany jest ekran programu, wróć do pracowni przyciskiem w nagłówku.

## Integracja

- [Polecenia i API](light/API.md) opisują JS, OpenAPI, plan JSON, przesyłanie wyniku do importowanego HTML i uprawnienia.
- [Usługi](light/INTEGRACJE.md) zawierają sprawdzone adresy, stan integracji i przykład planowania przez OQLLM. Domyślnie działa rozpoznawanie komend według reguł, bez LLM.
- [Raport](light/bench/dev4/README.md) oddziela pomiary od prognoz i podaje procedurę odtworzenia. W katalogu głównym `sha256sum -c SHA256SUMS` sprawdza integralność po rozpakowaniu, przed ponownym uruchomieniem benchmarków.
