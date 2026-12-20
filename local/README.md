# PageVM Local 0.17.0-dev.4 · praca offline

PageVM przygotowuje zestawienia z tabeli wydatków. W przeglądarce działają polski model mowy Vosk, router ONNX i edytory Writer oraz Calc z ZetaOffice WebAssembly. Możesz zatwierdzać każdy plan osobno albo raz określić uprawnienia dla bieżącej karty. Do działania Local wystarczy przeglądarka i pierwsza instalacja z serwera. Konto, zewnętrzne API i Docker są opcjonalne.

## Pierwsze uruchomienie

Rozpakuj ZIP. W katalogu `pagevm` uruchom serwer PHP CLI 8.1+.

```sh
php -S 127.0.0.1:8080 -t plesk/httpdocs plesk/bin/router.php
```

Otwórz [PageVM Local](http://127.0.0.1:8080/local/). Możesz również użyć Pythona 3.10+ przez `python3 pagevm local` i wtedy otworzyć [adres na porcie 8778](http://127.0.0.1:8778/local/). Obie metody korzystają z plików dołączonych do ZIP-a.

1. Zostaw około **335 MB na dane witryny** i dodatkowy zapas wolnego miejsca oraz pamięci RAM na modele, pliki tymczasowe i pracę edytora. Wybierz zwykły profil przeglądarki.
2. Na ekranie instalacji możesz kliknąć **Zachowaj silnik offline**. Przeglądarka sama decyduje, czy przyzna trwałe miejsce. Kliknij **Zainstaluj z pakietu** i poczekaj na otwarcie Writer. Opcja pobierania biura z CDN wymaga internetu.
3. Zapisz zakładkę z końcowym ukośnikiem `/local/`. Zapisz swoją pracę, zamknij kartę, zatrzymaj serwer przez Ctrl+C i odłącz sieć. Otwórz zakładkę w tym samym profilu. Zmiana protokołu, hosta lub portu oznacza odrębną pamięć witryny.

Silnik i modele mogą przetrwać restart przeglądarki. **Uprawnienia, niezapisany dokument i wyniki przechowywane w karcie znikają po jej przeładowaniu lub zamknięciu.** Po wyczyszczeniu danych witryny powtórz instalację. Przy problemach z dużym plikiem sprawdź dostępną pamięć, uruchom ponownie serwer i spróbuj zainstalować pakiet jeszcze raz.

## Pierwsze zadanie głosowe

1. Kliknij **Zleć zadanie**. Pozostaw trzy przykładowe pozycje o sumie **450,00 zł**.
2. Wybierz **Nadaj uprawnienia**. Zaznacz **Twórz dokumenty i arkusze** oraz **Wykonuj rozpoznane polecenia głosowe**. Na próbę ustaw jedno zadanie, pięć minut, trzy wiersze i 450 zł. Kliknij **Włącz autonomię**.
3. Wybierz **ODS + PDF**. Ten przycisk przekazuje przykładowe nagranie do rozpoznania i od razu zleca zadanie. Aby użyć własnego głosu zamiast próbki, wybierz **Nagraj polecenie**, zezwól przeglądarce na dostęp do mikrofonu, powiedz „Komputer zapisz arkusz i przygotuj dokument koniec” i kliknij **Zakończ nagranie**.
4. Poczekaj na **Zweryfikowano**. Pobierz arkusz ODS, dokument PDF i dziennik wyniku. Kliknij **Wyłącz autonomię**, aby powrócić do ręcznego zatwierdzania planów.

Próbki, mikrofon i **Wczytaj WAV** mają takie samo uprawnienie do wykonywania poleceń. Przy aktywnej sesji każde z tych wejść może uruchomić zadanie bez osobnej akceptacji. Nagrywanie uruchamiasz przyciskiem, a po 18 sekundach kończy się automatycznie. Do importu użyj WAV o długości od 0,3 do 20 s i wielkości do 4 MiB. Zalecany format to PCM 16 bitów, mono, 16 kHz.

| Pełna fraza po polsku | Wynik w Local |
|---|---|
| Komputer policz sumę koniec | Suma pozycji w PLN |
| Komputer zapisz arkusz i przygotuj dokument koniec | Calc ODS i Writer PDF |
| Komputer przygotuj dokument i tabelę dla biura koniec | Writer DOCX i Calc XLSX |

Wypowiedz pełną frazę bez dodatkowych słów. Lista znajduje się w panelu **Próbki i polecenia głosowe** oraz w [gramatyce](grammar.json). Fraza ze sprawdzaniem ekranu wymaga [pulpitu Docker z OCR](../light/desktop/README.md). Próbka **Odmowa** służy do sprawdzenia odrzucenia nagrania. Jeśli polecenie jest niepewne, powtórz je albo wpisz tekst.

## Co obejmują uprawnienia

| Ustawienie | Domyślnie po włączeniu | Możliwa zmiana |
|---|---|---|
| Podliczanie kwot | Dozwolone | Wyłącz autonomię, aby wymagać potwierdzenia |
| Tworzenie plików | Wyłączone | Włącz łącznie ODT, DOCX, PDF, ODS i XLSX |
| Wykonywanie z głosu | Wyłączone | Włącz dla mikrofonu, próbek oraz plików WAV |
| Liczba zadań | 6 | Od 1 do 50 |
| Ważność sesji | 30 min | Od 1 do 60 min |
| Liczba wierszy | 100 | Od 1 do 500 na zadanie |
| Suma pozycji | 5000 zł | Górna granica pojedynczego zestawienia w PLN |

Router porównuje cały plan z uprawnieniami i sprawdza ponownie dane przed wykonaniem. Dla mowy wymaga zgodności polecenia z gramatyką i planem ONNX. Gdy plan zawiera choć jeden zabroniony krok, zadanie zostaje odrzucone w całości. Odmowa przed rozpoczęciem nie zużywa limitu. Uruchomiona próba liczy się nawet wtedy, gdy później wystąpi błąd. Wieloetapowe polecenie zajmuje jedno miejsce w limicie.

**Wyłącz autonomię** blokuje kolejne operacje. Rozpoczęty krok może się zakończyć. Wcześniejszych działań nie da się w ten sposób cofnąć. Po wyczerpaniu limitu lub upływie czasu wyłącz sesję i nadaj nowe uprawnienia. Samo schowanie panelu pozostawia uprawnienia włączone.

**Ryzyko błędnego rozpoznania.** Model rozpoznaje słowa, ale nie potwierdza tożsamości mówiącego. Hałas, odtwarzane nagranie lub cudzy głos mogą wywołać dozwoloną czynność. Korzystaj z zaufanych plików, przyznawaj tylko potrzebne uprawnienia i wyłączaj sesję przed udostępnieniem karty. Słowo „koniec” zamyka frazę. Do odwołania uprawnień użyj przycisku.

## Polecenia tekstowe i dokumenty

Wpisz „Zapisz arkusz ODS, potem utwórz dokument PDF”. W aktywnej sesji kliknij **Wykonaj**. W trybie ręcznym kliknij **Pokaż plan**, sprawdź kroki `CALC ODS` i `WRITER PDF` oraz sumę, a następnie **Zatwierdź i wykonaj**. Tekstem możesz połączyć do czterech różnych czynności słowem „potem”. [Opis DSL i modelu](../light/slm/README.md) zawiera dodatkowe przykłady.

Źródłem danych jest tabela panelu. **Wczytaj CSV** przyjmuje UTF-8 z nagłówkiem i dwiema kolumnami rozdzielonymi średnikiem. Podaj nieujemne kwoty PLN z maksymalnie dwiema cyframi po przecinku. Zobacz [przykładowy CSV](../light/examples/projekt.csv). Przygotowane pliki powstają osobno. Otwarty edytor zachowuje swoją treść.

Wykonawca ponownie otwiera pliki edytowalne i sprawdza treść lub formułę oraz sumę. Przy PDF sprawdza dokument pośredni i nagłówek pliku. Przed wysłaniem PDF obejrzyj układ stron. Dla ręcznej edycji **Otwórz…** przyjmuje ODT, DOCX, ODS i XLSX do 64 MiB. Użyj **Pobierz kopię** przed przełączeniem dokumentu.

W karcie dostępny jest ostatni poprawny wynik oraz do ośmiu wcześniejszych. Po odmowie możesz wciąż widzieć poprzedni rezultat. Sprawdź komunikat zadania, kwotę i liczbę wierszy. Plik `PageVM-wynik.json` zawiera plan, czasy, sumy SHA-256 i przy sterowaniu głosem również rozpoznany tekst. W sekcji **Dziennik sesji** możesz pobrać historię ostatnich 50 zdarzeń. Przed udostępnieniem dzienników sprawdź ich zawartość.

## Wymagania i publikacja

Użyj HTTPS lub adresu lokalnego, np. `127.0.0.1`. Otwieranie pliku przez `file://` nie zapewnia obsługi Service Workera. Potrzebne są Cache Storage, WebAssembly i izolacja strony. Do nagrywania wymagane są też dostęp do mikrofonu i MediaRecorder. Gdy nagrywanie jest niedostępne, użyj WAV. Obsługa zależy od przeglądarki i pamięci urządzenia. Punktem odniesienia jest Chromium na Linuksie.

Na serwerze wystaw wyłącznie [katalog publiczny Pleska](../plesk/README.md) z kompletnym `vendor/`. Więcej informacji zawierają [wykaz komponentów](notices.txt) i [informacje o silniku mowy](VOICE-NOTICES.txt).
