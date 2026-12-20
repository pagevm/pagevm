# Głos offline · PageVM dev.4

Włączenie głosu w uprawnieniach oznacza zgodę na realizację rozpoznanych poleceń aż do wyczerpania lub odwołania przydziału. Używaj najmniejszego potrzebnego zakresu, liczby prób i czasu. Wybierz właściwą tabelę. Głos nie potwierdza tożsamości. Inna osoba lub nagranie mogą wydać poprawne polecenie. Przed zmianą zamiaru zamknij sesję autonomii w panelu. Nie polegaj na słowie „nie” ani na odtwarzaniu próbek odmowy.

## Frazy

Wypowiedz jedno pełne zdanie. Zacznij od „komputer”, zakończ słowem „koniec”. Każdy zwrot oznacza konkretny zestaw czynności. Słuchanie mikrofonu i wczytanie pliku to oddzielne sposoby dostarczenia nagrania.

| Wypowiedz dokładnie | Zakres | Oczekiwane kroki |
|---|---|---|
| komputer policz sumę koniec | oba tryby | `TOTAL SHOW` |
| komputer zapisz arkusz i przygotuj dokument koniec | oba tryby, dokumenty | `CALC ODS` i `WRITER PDF` |
| komputer przygotuj dokument i tabelę dla biura koniec | Local, dokumenty | `WRITER DOCX` i `CALC XLSX` |
| komputer policz sumę i sprawdź ekran koniec | pulpit, OCR | `TOTAL SHOW` i `AUDIT OCR` |
| komputer anuluj zadanie koniec | próbka kontrolna | odmowa rozpoczęcia zadania, bez przerwania innego procesu |

Na pulpicie proces dokumentów generuje dodatkowo ODT, zapis terminala i WAV, a proces OCR również obraz. Przydział uwzględnia efekty całego procesu.

## Jak rozpoznawany jest głos

Krótki polski komunikat → Vosk z gramatyką → pełny dopuszczony zwrot → rozwinięcie na polecenie po polsku → model ONNX → sprawdzenie oczekiwanego DSL i uprawnień → wykonawca. Słownik [grammar.json](../../../local/grammar.json) obejmuje cztery dozwolone zwroty, słowa odmowy i znacznik nieznanej mowy. Lista głosowa jest ograniczona. Pełny język interfejsu tekstowego pozostaje dostępny z klawiatury.

[Ścieżka w przeglądarce](../../../local/speech.mjs) dekoduje mowę przez Vosk w WebAssembly w procesie roboczym. [Pulpit](../../runner/speech.py) używa lokalnej biblioteki Vosk. Dźwięk wejściowy dla dekodera to 16 000 próbek na sekundę, mono, 16-bitowy PCM, od 0,3 s do 20 s. Przeglądarka przetwarza także formaty obsługiwane przez jej dekoder do 4 MiB. Nagranie zgodne z prostym nagłówkiem WAV przechodzi bez ponownego kodowania. Pozostałe są dekodowane i normalizowane przed przekazaniem do lokalnego dekodera lub prywatnego serwera kontenera. Ograniczenia mikrofonu i przeglądarki mogą skracać dostępny czas.

Sprawdzana jest pełna fraza łącznie z zakończeniem. Wymagany wynik Vosk dla każdego słowa to co najmniej 0,85. We wczesnym teście wyrazy „nie” bywały pomijane, a pozostałe słowa osiągały wysoki wynik. Dodano sprawdzenie przerw przed pierwszym słowem, pomiędzy słowami oraz po ostatnim słowie. Osiem lub więcej aktywnych ramek 10 ms w pojedynczej przerwie powoduje odmowę. Ramka jest aktywna przy średniej kwadratowej amplitudy powyżej 2,5% szczytu nagrania. Ten filtr ma ograniczenia. Może odrzucić poprawne zdanie wypowiedziane wolno lub w hałasie. Może też przeoczyć negację, np. jeśli ASR przydzieli ją do czasu innego słowa. Urządzenie decyduje o uprawnieniach niezależnie od treści mowy.

## Wyniki z 20 grudnia 2026

W każdym teście dwa dekodery otrzymały identyczne próbki. [A](speech-a.json) obejmuje 20 poleceń, 10 negacji oraz jedną próbę anulowania. Te profile wykorzystano przy tworzeniu filtra. [B](speech-b.json) zawiera trzy dodatkowe profile, 12 poleceń i 21 niedozwolonych nagrań, w tym brak zakończenia, obce zadanie, negację drugiej czynności i dodatkowy wyraz po zakończeniu. Po B nie zmieniano progów.

| Zestaw | Silnik | Poprawne przyjęcia | Poprawne odmowy | Pierwsze wywołanie | Mediana kolejnych |
|---|---|---:|---:|---:|---:|
| A | Chromium 158, WASM | 20/20 | 11/11 | 4278 ms | 444 ms |
| B | Chromium 158, WASM | 10/12 | 21/21 | 3442 ms | 470 ms |
| A | Vosk natywny, host Linux | 20/20 | 11/11 | 1083 ms | 101 ms |
| B | Vosk natywny, host Linux | 11/12 | 21/21 | 496 ms | 91 ms |

Błędy w B wynikały z odrzucenia nagrań profilu `pl+f3` przy tempie 125 słów na minutę. Dotyczyły audytu ekranu na obu silnikach oraz tworzenia ODS i PDF w przeglądarce. Nie wystąpiła błędna akceptacja w 32 próbach odmowy na silnik. Próbki to syntetyczna mowa eSpeak NG 1.52.0 i FFmpeg na Linuksie. Badanie nie mierzy jakości głosu ludzi, hałasu, rozpoznawania mówcy, mikrofonu ani czasu pracy biura.

Pomiar STT obejmuje odczyt przygotowanego nagrania w pamięci, dekodowanie i sprawdzenie frazy. Pierwsze wywołanie ładuje również model. Wynik WASM obejmuje lokalne pobranie silnika i modelu przez HTTP z pętli zwrotnej. W natywnym teście hosta model zachowano między próbkami. W profilu `PAGEVM_AUTO=1` model po zleceniu jest usuwany z pamięci podręcznej, aby zwolnić pamięć dla biura. Wyniki hosta nie przewidują kosztu emulacji procesora. Sprawdzono także [granice poprawnych wejść](speech-tests.txt), w tym rozmiar, nagłówek WAV, ciszę, zgodność zwrotu i przerwy akustyczne.

## Powtarzanie pomiarów

Uruchom w katalogu `pagevm` w przygotowanym środowisku testowym z Pythonem, Playwright, Chromium, eSpeak NG i FFmpeg. Skrypty używają katalogu tymczasowego. Tryb `browser` odczytuje Vosk z dołączonego katalogu `plesk/httpdocs/local/vendor`. Nie wymaga dla STT zewnętrznego API. Aby porównać obie ścieżki, ustaw `PAGEVM_VOSK_MODEL` na katalog rozpakowanego modelu PL oraz `PAGEVM_VOSK_LIB` na zaufaną bibliotekę libvosk.so albo zainstaluj pakiet Python vosk. Zastąp `browser` przez `both`. Skrypt zwraca błąd w razie fałszywej akceptacji. Liczba pozostałych błędów jest widoczna w podsumowaniu i JSON.

```sh
python3 -B light/bench/dev4/speech_validation.py
python3 -B light/bench/dev4/speech_bench.py --mode browser --out /tmp/voice-a.json
python3 -B light/bench/dev4/speech_bench.py --mode browser --additional --out /tmp/voice-b.json
```
