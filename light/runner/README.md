# Wykonawca zadań PageVM · dev.4

Wykonawca `pagevm.task/1` obsługuje jedno zadanie na raz w wybranym katalogu. W kiosku plan `pagevm.dsl/1` powstaje w Chromium na podstawie polecenia i bieżącej tabeli. Wykonawca ponownie wyznacza proces z DSL, kontroluje dane i w trybie autonomii sprawdza uprawnienia. Błąd na etapie kontroli wejścia zatrzymuje cały plan przed uruchomieniem aplikacji. Błąd wykonania zatrzymuje następne etapy. Już wykonane operacje mogą pozostawić pliki.

## Uprawnienia i wybór procesu

W [panelu noVNC](../desktop/README.md) wybierz **Nadaj uprawnienia**, ustal limity i kliknij **Włącz autonomię**. Wbudowany model i wykonawca działają lokalnie. Odtąd użytkownik zleca zadania bez zatwierdzania każdego planu. W trybie ręcznym nadal można skorzystać z podglądu i jednorazowego zatwierdzenia.

| Plan pulpitu | Przykład DSL | Wymagany komplet uprawnień `ops` |
|---|---|---|
| `total` | `TOTAL SHOW` | `TOTAL SHOW` |
| `documents` | `CALC ODS` lub `WRITER ODT` lub `WRITER PDF` | `TOTAL SHOW`, `CALC ODS`, `WRITER ODT`, `WRITER PDF` |
| `audit` | `AUDIT OCR` | `TOTAL SHOW`, `AUDIT OCR` |
| `report` | `REPORT PACK` albo dokumenty połączone z OCR | Wszystkie sześć operacji, w tym `REPORT PACK` |

Każdy proces pulpitu zapisuje przebieg terminala, polskie WAV i ZIP. Proces dokumentów tworzy zawsze komplet ODS, ODT oraz PDF, nawet gdy polecenie dotyczy tylko PDF. Kontrola uprawnień obejmuje te skutki. W PageVM Local edytor w przeglądarce przygotowuje tylko wybrane formaty. Dodatkowo obsługuje DOCX, XLSX i PDF z Calc. OCR ekranu wymaga pulpitu.

| Limit | Domyślnie w panelu | Zakres |
|---|---:|---|
| Liczba prób w sesji | 6 | 1–50 |
| Czas ważności | 30 min | 1–60 min w panelu, 1–3600 s w API |
| Wiersze na zadanie | 100 | 1–500 |
| Łączna kwota na zadanie | 5000 zł | 0–49 999 999 995 zł |
| Dokumenty, OCR i głos | wyłączone | Każdy zakres osobno, OCR na pulpicie |

Ustawienia obejmują kwotę pojedynczego zadania. Zmiana tabeli przed wykonaniem wymaga ponownego zlecenia. Panel rezerwuje próbę po weryfikacji planu, a serwer zmniejsza licznik po uruchomieniu zadania. Komunikacja przerwana w tym momencie może spowodować różnicę między licznikami. Odrzucenie planu przed rezerwacją nie zużywa próby. Dane o uprawnieniach pozostają w pamięci, a dane wyjściowe zostają na woluminie.

**Wyłącz autonomię** blokuje rozpoczynanie następnych zadań z dotychczasowym uprawnieniem. Nie przerywa już rozpoczętego procesu na pulpicie ani nie usuwa wyników. Po wyczerpaniu limitu wyłącz autonomię, zanim ponownie wybierzesz tryb ręczny lub nadasz nowy zakres. Przy zamykaniu strony panel próbuje odwołać uprawnienie. Jeśli komunikacja zostanie przerwana, serwer może zachować je do czasu wygaśnięcia, zastąpienia lub zakończenia sesji serwera. Dostęp administracyjny i bezpośrednie wywołania CLI pozostają poza tym mechanizmem.

## Co wykonują poszczególne plany

Dodanie `TOTAL SHOW` do innych operacji nie zmienia planu. W CLI możesz wybrać plan bezpośrednio.

| Plan | Etapy | Kiedy wybrać |
|---|---|---|
| `total` | PTY, TTS | Potrzebujesz sumy i nagrania |
| `report` | opcjonalne rozpoznanie WAV, PTY, Chromium, OCR, Calc, Writer, TTS | Chcesz sprawdzić wynik kilkoma metodami i dostarczyć dokumenty |
| `documents` | PTY, Calc, Writer, TTS | Potrzebujesz arkusza, dokumentu i PDF. Oszczędzasz uruchomienie drugiego Chromium |
| `audit` | PTY, Chromium, OCR, TTS | Sprawdzasz ekran, wykres i podsumowanie aplikacji WWW. Bez tworzenia dokumentów biurowych |

Pulpit używa tych samych usług niezależnie od planu. Warianty skrócone oszczędzają pracę, rozmiar zbudowanego obrazu pozostaje taki sam.

## W Docker Compose

Po rozpakowaniu wpisz w katalogu `pagevm` polecenie `sh Tiger.sh --demo`. Do powtórzenia testu na już otwartym pulpicie wystarczy `sh Tiger.sh zadanie`. Możesz użyć własnego CSV.

```sh
sh Tiger.sh zadanie light/examples/projekt.csv report
sh Tiger.sh zadanie light/examples/projekt.csv documents
sh Tiger.sh zadanie light/examples/projekt.csv audit
sh Tiger.sh zadanie light/examples/projekt.csv total
```

`--demo` oraz `zadanie` bez parametrów wymagają rozpoznania dołączonej próbki WAV. Podanie ścieżki do CSV uruchamia plan z potwierdzeniem przez wywołanie CLI. Skrypt przesyła zawartość pliku przez standardowe wejście do kontenera. Ścieżka pozostaje po stronie hosta. Odbiera gotowe archiwum w `out/zadanie-…/raport.zip`. Przy zmianie profilu najpierw zakończ poprzednią sesję przez `sh Tiger.sh stop`. Żeby po zbudowaniu wyłączyć dostęp przeglądarki do internetu, uruchom `PAGEVM_INTERNET=0 sh Tiger.sh --demo`.

Wariant `sh Tiger.sh --auto` udostępnia panel noVNC z ręcznym i autonomicznym uruchamianiem planów. W trybie ręcznym użyj **Pokaż plan** oraz **Zatwierdź i wykonaj**. Oddzielny przycisk **Uruchom zadanie** włącza gotowy raport z opcjonalną starszą próbką WAV. Polecenie `sh Tiger.sh odbierz` pobiera także inne pliki z Downloads. Sprawdź zawartość przed udostępnieniem.

## Wejście i wynik

Router ONNX przyjmuje 1–500 pozycji, nazwy do 80 znaków i polecenie do 480 znaków. Każdy z maksymalnie czterech kroków może mieć do 220 znaków. Dla bezpośredniego wywołania wykonawcy obowiązują szersze limity.

CSV w UTF-8 z dwoma nagłówkami i co najmniej jedną pozycją. Stosuj średnik, jeżeli używasz przecinka dziesiętnego. CLI obsługuje także separator przecinkowy. Kwoty są nieujemne i mają maksymalnie osiem cyfr przed przecinkiem i dwie po nim. Nazwy do 100 znaków bez znaków sterujących, średnika i cudzysłowu. Pierwszym znakiem nazwy nie może być znak formuły `=`, `+`, `-` ani `@`. Obowiązuje limit 2000 pozycji, 600 000 bajtów pliku i 200 000 jednostek UTF-16 w znormalizowanym arkuszu. Panel ma dodatkowy limit 200 000 bajtów całego żądania JSON.

```csv
Pozycja;Kwota
Obudowa;160,20
Sterownik;230,40
Zasilanie;59,40
```

1. **Głos.** W autonomii [speech.py](speech.py) rozpoznaje pełne komendy ze słowami „komputer” i „koniec” zgodnie z [gramatyką](../../local/grammar.json). Wymagany wynik Vosk dla każdego słowa to co najmniej 0,85. Dekoder sprawdza również nierozpoznane fragmenty. Rozpoznanie odbywa się przed uruchomieniem planu. Osobny, starszy wariant `--voice-demo` w CLI oraz opcjonalna próbka ręcznego raportu rozpoznają komendę „uruchom raport” z progiem 0,80. [Warunki starszego wariantu](VOICE.md).
2. **TUI.** `tui.py` działa w procesie potomnym z prawdziwym pseudoterminalem POSIX. Wykonawca czeka na kolejne zachęty i wysyła `1`, `2` oraz `q`. Zapisuje przebieg w `terminal.txt`. Menu można sprawdzić ręcznie przez `python3 light/runner/tui.py`.
3. **GUI i OCR.** Playwright uruchamia osobne Chromium z włączoną opcją sandbox i pustym profilem. Wczytuje lokalny `PageVM.html` w kontekście offline, wkleja dane w edytorze CSV, sprawdza liczbę wierszy i sumę. Tesseract otrzymuje wyłącznie wycinek widocznych cyfr `total.png`. Przy nieudanym odczycie druga próba zmienia krój pisma. Playwright sprawdza również raport i liczbę słupków wykresu. Kwota wejściowa, tekst na stronie, wynik PTY i OCR muszą być zgodne co do grosza.
4. **UNO.** LibreOffice pracuje w osobnym profilu. Calc przelicza formułę SUM i zapisuje `ledger.ods`. Writer zapisuje `report.odt` i eksportuje `report.pdf`. Wykonawca ponownie otwiera ODS i ODT oraz kontroluje nagłówek PDF. Osobny test eksportu w Local sprawdza również tekst PDF przez `pdftotext`.
5. **TTS.** eSpeak NG zapisuje polską odpowiedź w `result.wav`. noVNC przenosi obraz i sterowanie. Aby usłyszeć odpowiedź, odtwórz pobrany plik.
6. **Kontrola.** Plik `result.json` zawiera wersję schematu, wariant, czasy, kwotę w groszach, stan poszczególnych kroków i sumy SHA-256 produktów. W kontenerze wyniki zostają w `~/Stan/jobs/` i `~/Downloads/`. Na hoście poza Dockerem domyślny katalog to `out/tasks/`. Pliki nie są automatycznie usuwane. Dzienniki i pliki wynikowe mogą zawierać dane finansowe.

## Własne środowisko Linux

Podgląd kolejności operacji wymaga tylko Pythona 3.10+.

```sh
python3 pagevm task --plan --voice-demo
python3 pagevm task --plan --workflow documents
```

Na Debianie zainstaluj `python3-venv`, `python3-uno`, `libreoffice-calc`, `libreoffice-writer`, `chromium`, `chromium-sandbox`, `tesseract-ocr`, `tesseract-ocr-eng`, `espeak-ng` i do testów `poppler-utils`. Użyj zwykłego użytkownika z dostępnymi przestrzeniami nazw użytkownika. Przykład przygotowania lokalnych zależności.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install playwright==1.62.0 vosk==0.3.45
python3 light/desktop/install_model.py --target "$PWD/out/vosk-pl"
export PAGEVM_VOSK_MODEL="$PWD/out/vosk-pl"
export PAGEVM_CHROMIUM=/usr/lib/chromium/chromium
python3 pagevm task --voice-demo
python3 pagevm task --csv light/examples/projekt.csv --workflow audit
python3 pagevm task --csv light/examples/projekt.csv --voice moje-nagranie.wav
```

`PAGEVM_UNO_PYTHON` powinien wskazywać interpreter z modułem `uno`, domyślnie `/usr/bin/python3`. Standardowo połączenie z LibreOffice używa lokalnego kanału UNO pipe. `PAGEVM_SOFFICE` wskazuje program uruchomieniowy. Eksperymentalny `PAGEVM_UNO_LOCAL=1` inicjuje LibreOfficeKit i lokalny UNO w osobnym procesie roboczym bez X11. Wymaga zgodnych wersji bibliotek. Dla wolnego emulatora można podnieść `PAGEVM_TIMEOUT_MS` dla Playwright i `PAGEVM_UNO_TIMEOUT` dla UNO. W Compose oba limity ustawiono na 360 sekund. Możesz je zmienić przed utworzeniem kontenerów, np. `PAGEVM_TIMEOUT_MS=60000 PAGEVM_UNO_TIMEOUT=90 sh Tiger.sh --demo`. Dotyczą odpowiednio operacji Playwright i procesu UNO. Nie jest to wspólny czas całego zadania.

## Interfejs i granice automatyzacji

Szczegóły protokołu, błędów i nagłówków zawiera [opis API](../API.md). W kiosku aktywne uprawnienie jest jedynym zakresem automatyzacji. Przy wyłączonej autonomii typowy ręcznie zatwierdzony plan trafia do `POST /task/start` w tej postaci.

```json
{"rows":[["Obudowa",16020],["Sterownik",23040]],"voice":false,"dsl":["TOTAL SHOW","CALC ODS"],"requestId":"0123456789abcdef0123456789abcdef"}
```

Dla każdego zlecenia wygeneruj nowy identyfikator z 32 znaków `0–9` i `a–f`. W trybie autonomicznym dołóż dokładnie dwa pola, `grantId` oraz `source` o wartości `text` lub `voice`. Dla głosu wcześniej wywołaj `POST /task/listen` z tym samym uprawnieniem. W każdym zleceniu DSL pozostaw `voice: false`, bo to pole dotyczy starszej próbki. Wykonawca kontroluje zgodność głosowego DSL z ostatnią poprawnie rozpoznaną komendą i po przyjęciu zlecenia usuwa to powiązanie. Dla źródła tekstowego osobne rozpoznawanie nie jest potrzebne.

Odczytaj `GET /task/state?requestId=0123456789abcdef0123456789abcdef` z tym samym uprawnieniem. Bez parametru zobaczysz ostatnie zadanie całego pulpitu, również po zleceniu z CLI. Sprawdź `requestId`, `job`, `dsl`, `workflow`, `count`, `amountCents` oraz `rowsSHA256` względem danych wejściowych. Skrót pochodzi z UTF-8 zapisu `JSON.stringify(rows)` bez odstępów. Za ukończone zlecenie DSL uznaj tylko wynik z `status: "ok"` i `verified: true`. Serwer sprawdza dowody adapterów, pliki i ich kopie w archiwum. Zmiana lub usunięcie produktu może unieważnić późniejszy odczyt. W kontenerze szukaj dziennika w `~/Stan/jobs/pagevm-router-<requestId>/result.json` i archiwum w `~/Downloads/pagevm-router-<requestId>.zip`.

Starszy format z samymi polami `rows` i `voice` uruchamia gotowy raport tylko przy braku aktywnego uprawnienia serwera. Port kiosku pozostaje wewnątrz kontenera. Most `/v1/run` nie udostępnia operacji kiosku. Natywne CLI zwraca JSON na stdout i niezerowy kod procesu po błędzie.

Przerwanie po błędzie pozostawia stan i częściowe pliki do diagnozy. Następne wywołanie tworzy osobny katalog. Po przerwaniu procesu panel sprawdza blokadę zadania, aby można było ponowić pracę. Nie ma wznawiania w środku operacji UNO. Przed ponowieniem sprawdź wynik. Wykonawca nie przyjmuje poleceń powłoki, URL-i ani makr. Rozpoznawanie cyfr na jednym ekranie nie daje sterowania dowolnym programem. Do nowej aplikacji potrzebny jest odrębny adapter z testem wyniku.

## Sprawdzenie uprawnień

Z katalogu `pagevm/light` uruchom `python3 -B -m unittest -v runner.test_grants runner.test_dsl`. Testy HTTP obejmują m.in. limity, zmianę uprawnienia, cofnięcie podczas rozpoznawania, zgodność operacji z frazą i równoległe próby wykorzystania ostatniego zlecenia. Testy polityki używają kontrolowanych odpowiedzi adapterów. Rzeczywiste rozpoznawanie opisano w [pomiarach głosu](../bench/dev4/speech.md).
