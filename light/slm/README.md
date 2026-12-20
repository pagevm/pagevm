# PageVM-DSL-RNN-1

Ten mały model językowy generuje komendy DSL dla zadania na tabeli wydatków. To warunkowa sieć rekurencyjna wytrenowana od zera. Rozpoznaje krótki język poleceń po polsku i angielsku. Nie prowadzi dialogu, nie odczytuje znaczenia otwartego dokumentu i nie wybiera narzędzi spoza listy.

## Przepływ

1. [Router](../../local/router.mjs) normalizuje tekst, waliduje tabelę i dzieli polecenie na 1–4 kroki. Możesz użyć słowa „potem”, „następnie”, „then”, średnika lub nowej linii. Każdy krok może mieć do 220 znaków, całe polecenie do 480. Format CSV to nagłówek i 1–500 par `Nazwa;123,45`. Wartości są nieujemne. Obliczenia odbywają się w całkowitych groszach. Model otrzymuje tekst polecenia. Dane z tabeli trafiają do wykonawcy osobno.
2. Filtr odrzuca m.in. część żądań wysyłki, przelewów i negacji. Dla każdej dopuszczonej frazy przeglądarka wyznacza wektor słów i trigramów znakowych. Model przewiduje następny symbol na podstawie tego wektora, poprzedniego symbolu i pamięci. Dekoder wybiera najbardziej prawdopodobny symbol, maksymalnie trzy przejścia łącznie ze znacznikiem końca.
3. Dwa wyrazy rozkazu tworzą jedną operację. Router kontroluje wynik dla każdego symbolu (≥ 0,64), pokrycie słownika (≥ 0,32), jawne formaty, brak powtórzeń i możliwości sesji. Progi są heurystyczne. Wysoka wartość nie gwarantuje prawidłowej interpretacji. W trybie ręcznym użytkownik akceptuje plan. W trybie autonomii przed startem sprawdzany jest przyznany zakres całej sesji, wraz ze skutkami pośrednimi. Brak zgodności blokuje wykonanie. Nie ma połączenia z zewnętrznym modelem ani awaryjnego wykonania tekstu w powłoce.
4. Przed wykonaniem interfejs ponawia planowanie i sprawdza m.in. skrót danych. Lokalnie biuro tworzy osobne dokumenty. Na pulpicie kiosk tłumaczy plan na jeden ustalony proces. Wykonawca sprawdza wejście niezależnie od interfejsu. Po błędzie praca zatrzymuje się. Brak automatycznej zmiany celu i ponownych prób z inną interpretacją.

| Polecenie | DSL | Local | Pulpit `--auto` |
|---|---|---|---|
| Podlicz kwoty | `TOTAL SHOW` | Suma i dziennik | `total` |
| Zapisz arkusz ODS, potem utwórz dokument PDF | `CALC ODS` → `WRITER PDF` | Dwa pliki | `documents` |
| Utwórz dokument ODT | `WRITER ODT` | ODT | `documents` |
| Utwórz dokument DOCX | `WRITER DOCX` | DOCX | Niedostępne |
| Zapisz tabelę jako XLSX | `CALC XLSX` | XLSX | Niedostępne |
| Zapisz tabelę z programu Calc jako PDF | `CALC PDF` | PDF | Niedostępne |
| Sprawdź sumę przez OCR | `AUDIT OCR` | Niedostępne | `audit` |
| Przygotuj pełny raport | `REPORT PACK` | Niedostępne | `report` |

W `--auto` połączenie dokumentów z OCR uruchamia `report`. Proces `documents` zawsze zapisuje ODS, ODT, PDF, wyjście terminala i WAV, także dla jednego dokumentu w planie. `report` dodaje test zrzutu ekranu. Strona publiczna nie ma połączenia z prywatnym pulpitem.

## Przykład w konsoli strony Local

```js
const router = await import('./router.mjs')
const rows = router.readCSV('Nazwa;Kwota\nKabel;2,40\nGniazdo;17,60')
const plan = await router.plan('Zapisz arkusz ODS, potem utwórz dokument PDF', rows)
console.log(plan.dsl, plan.amountCents, plan.rowsSHA256)
```

Ten fragment jedynie planuje. Wykonanie wymaga zatwierdzenia planu lub aktywnych uprawnień sesji. Schemat `pagevm.dsl/1` wiąże plan z sesją wykonawcy, skrótem danych, liczbą pozycji i oczekiwaną kwotą. [Kod interfejsu](../../local/route-ui.mjs) pokazuje weryfikację plików. [Kiosk](../runner/kiosk.py) obsługuje drugi tryb.

## Parametry i odtwarzanie

Wersja z paczki ma 71 248 parametrów, pamięć o 48 elementach, 16 symboli i 6804 wygenerowane pary treningowe. Ziarno wynosi 271204. Graf ONNX opset 17 ma 285 546 bajtów. W przeglądarce działa ONNX Runtime Web 1.22.0, WASM, jeden wątek. Słownik i skrót modelu są w `local/route.json`. Do użycia modelu nie trzeba instalować Pythona ani narzędzi ML.

W osobnej kopii roboczej z katalogu `pagevm` możesz powtórzyć trening. Różnice bibliotek numerycznych i platformy mogą zmienić wagi. Po zmianie modelu ponów testy oraz przebuduj paczkę. Przed wdrożeniem zmień wersję cache w `local/sw.js`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install numpy onnx==1.17.0 protobuf==5.29.4
OPENBLAS_NUM_THREADS=1 .venv/bin/python light/slm/train.py
python3 light/release ../test.zip
```

Wyniki są w [raporcie](../bench/dev3/README.md). Zbiór testowy był niewielki. Frazy wieloznaczne mogą przejść kontrolę, dlatego przed zatwierdzeniem przeczytaj konkretne operacje i kwotę.

## Autonomia sesji w dev.4

[Polityka](../../local/autonomy.mjs) ogranicza działania, wiersze, sumę tabeli, liczbę prób i czas sesji. Głos potrzebuje odrębnej zgody. [Gramatyka](../../local/grammar.json) mapuje pełne rozpoznane frazy na kanoniczny tekst. Wynik ONNX musi odpowiadać dozwolonym dla danej frazy krokom. Przy niepewnym zamiarze użyj trybu ręcznego. [Benchmark](../bench/dev4/README.md) podaje wyniki oraz ograniczenia.
