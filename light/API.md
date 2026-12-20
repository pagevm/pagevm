# Interfejsy PageVM · 0.17.0-dev.4

## Który interfejs wybrać

| Środowisko | Uruchomienie z katalogu `pagevm` | Gdzie działa automatyzacja |
|---|---|---|
| PageVM Local | `php -S 127.0.0.1:8080 -t plesk/httpdocs plesk/bin/router.php`, następnie [Local](http://127.0.0.1:8080/local/) | W bieżącej karcie. Model ONNX, Vosk i edytor WebAssembly działają na urządzeniu. PHP udostępnia pliki. |
| Pulpit z wykonawcą | `sh Tiger.sh --auto` | W kiosku Chromium działają ONNX i panel sterowania. Vosk, PTY, OCR, LibreOffice UNO i synteza mowy działają w kontenerze. |
| Lekka pracownia | `python3 pagevm` lub samodzielny `PageVM.html` | Własny parser, obiekt `PageVM` i opcjonalny most `/v1/` po uruchomieniu serwera Python. |

### Sesja autonomiczna w Local i na pulpicie

Domyślnie użytkownik zatwierdza plan. W panelu **Zleć zadanie** wybierz **Nadaj uprawnienia**, ustaw skutki i limity, a następnie **Włącz autonomię**. Teraz **Wykonaj** uruchamia zadanie tekstowe bez dodatkowego pytania. Po zezwoleniu na głos wybór próbki lub nagrania od razu zleca jego rozpoznanie i wykonanie. Używaj zaufanego audio. Stosuj **Wyłącz autonomię** przed oddaniem sesji innej osobie.

[Moduł sesji](../local/autonomy.mjs) tworzy politykę przez `buildGrant(engine, options)` i udostępnia `createSession(engine, remote)`. W sesji dostępne są `allow`, `run`, `info` oraz `revoke`. Funkcja `run` potrzebuje funkcji odczytu danych, powiadamiania i wykonania zadania, dla głosu również dekodera. Wzorcowy kod zawierają [panel](../local/session.mjs), [integracja edytora](../local/route-ui.mjs) i [integracja kiosku](ui/tasks.js). [Model i format DSL](slm/README.md) opisują sam proces planowania.

Każde polecenie ma 1–4 różne operacje. Panel sprawdza aktualny arkusz, kwotę, czas sesji, uprawnienia do wszystkich skutków planu i zgodność z ponownym planowaniem. Polecenie głosowe wymaga dokładnego dopasowania frazy do [gramatyki](../local/grammar.json) oraz zgodności żądanych operacji z wynikiem ONNX. Panel rezerwuje jedno podejście przed rozpoczęciem wykonania. Nie zwraca go po błędzie wywołania. Dziennik sesji można pobrać z panelu. Obowiązują [ograniczenia wykonawcy](runner/README.md).

W Local uprawnienia są stanem karty i wygasają z jej zamknięciem. Po instalacji zachowaj dane witryny dla pracy offline. Mikrofon wymaga zgody przeglądarki. Aplikacja nie ma całodobowego nasłuchu. W Dockerze użyj próbek albo WAV dostępnego w systemie plików pulpitu. noVNC nie przekazuje mikrofonu hosta.

## Prywatny interfejs kiosku Docker

Poniższe adresy są wewnętrzne. Nie publikuj ich na Plesku ani przez przekierowanie portów. Dostęp jest ograniczony do własnego adresu kiosku na pętli zwrotnej z nagłówkiem sesji `X-PageVM-Task`. POST wymaga zgodnego `Origin`, pojedynczej długości treści oraz `application/json` do 200 000 B, z wyjątkiem WAV. Identyfikatora uprawnienia nie umieszczaj w adresach, dziennikach ani magazynie przeglądarki.

| Żądanie | Kontrakt |
|---|---|
| `POST /task/grant` | Dokładnie `ops`, `maxRows`, `maxCents`, `maxRuns`, `ttlSec`, `voice`. Odpowiedź 200 zawiera `grantId` o długości 64 znaków szesnastkowych, `expiresAt` w ms od epoki Unix i `remaining`. Nowe nadanie zastępuje poprzednie. |
| `POST /task/listen` | Przy aktywnym uprawnieniu do głosu wyślij `audio/wav` i nagłówek `X-PageVM-Grant` z wartością `grantId`. Odpowiedź zawiera transkrypcję, polecenie, oczekiwany DSL, czas i dane dekodera. Samo rozpoznanie nie uruchamia zadania. |
| `POST /task/start` | W autonomii wymagane są `rows`, `voice: false`, `dsl`, `requestId`, `grantId` i `source` równe `text` albo `voice`. Dla głosu DSL musi być identyczny z wynikiem ostatniego rozpoznania w tym uprawnieniu. Po przyjęciu zlecenia serwer czyści to powiązanie. Odpowiedź 202 oznacza przyjęcie do wykonania. |
| `GET /task/state?requestId=…` | Sprawdź tożsamość zlecenia, plan, dane, `status` i `verified`. Adres bez parametru zwraca ostatnie zadanie całego pulpitu. |
| `POST /task/revoke` | Wyłącz możliwość rozpoczynania kolejnych zadań przez obiekt JSON z jedynym polem `grantId`. Cofnięcie nie wycofuje pracy przyjętej do wykonania. |

Przykład zakresu pozwalającego na sumę i audyt ekranu przez 30 minut, z limitem trzech zadań po maksymalnie 100 wierszy i 5000 zł każde.

```json
{"ops":["TOTAL SHOW","AUDIT OCR"],"maxRows":100,"maxCents":500000,"maxRuns":3,"ttlSec":1800,"voice":true}
```

Kwoty w API są całkowitymi liczbami groszy. Szczegóły [limitów i skutków](runner/README.md) wynikają z rzeczywistego przebiegu, także przy poleceniach łączonych. Dla WAV wymagany jest kanoniczny 44-bajtowy nagłówek, PCM 16-bit mono 16 kHz, 0,3–20 s, łącznie do 640 044 B. Warstwa HTTP odrzuca ciała większe niż 700 000 B. Panel wykonuje konwersję przed wysyłką.

- **400** oznacza wadliwy format żądania lub danych.
- **403** oznacza odrzucenie sesji, zakresu, limitu lub żądania spoza zaufanego pochodzenia.
- **409** oznacza zajęty pulpit albo już użyty identyfikator zlecenia.
- **422** oznacza odrzucone nagranie.
- **503** oznacza niedostępność dekodera lub błąd obsługi stanu bądź zadania.

Wewnętrzny klucz kiosku pozwala nadać nowe uprawnienie. Osoba kontrolująca noVNC może zmieniać zakres. Ten mechanizm ogranicza sesję automatyzacji na zaufanym stanowisku. Nie zapewnia rozdzielenia użytkowników ani kontroli nad dostępem administracyjnym do Dockera. W razie utraty komunikacji sprawdź stan i archiwa przed ponowieniem.

## PageVM Light jako wspólny punkt sterowania

Najprostsza ścieżka używa lokalnego parsera polskich poleceń, tego samego planu JSON, wykonawcy w przeglądarce i potwierdzenia wyniku. Nie wymaga usług zewnętrznych. Obsługuje aplikacje pracowni. Komendy w terminalu nie uruchamiają dowolnego procesu na komputerze.

### Funkcje lekkiej pracowni

| Interfejs | Obsługiwany zakres | Granica |
|---|---|---|
| GUI | Przyciski, zakładki, import, eksport, wykres, raport i minutnik | Brak odczytu DOM innych kart lub aplikacji poza PageVM |
| TUI i powłoka | Zakładka Terminal oraz `./pagevm shell`, `run`, `say`, `install` i `report` | Terminal używa DSL. CLI wymaga karty z serwera, z wyjątkiem samodzielnych funkcji plikowych, planowania i narzędzi Dockera |
| VUI lekkiej pracowni | STT wstawia treść do pola tekstowego. Enter zatwierdza. TTS odczytuje wynik po włączeniu głosu | Dostępność silnika, polskiego głosu i mikrofonu zależy od urządzenia. Brak nasłuchu w tle |
| JavaScript | `PageVM.describe()`, `PageVM.plan(tekst)`, `await PageVM.run(plan)`, `PageVM.events()` | Tylko własny dokument. Zewnętrzny HTML działa w osobnej ramce |
| HTTP | `GET /v1/capabilities`, `POST /v1/run`. Publiczny opis lokalny `GET /v1/openapi.json` | Jedno stanowisko, prywatny lokalny token, bez dostępu przez sieć. Most jest wyłączony w samodzielnym HTML i kiosku Docker |
| Aplikacja HTML | `postMessage` z jedną sumą w groszach po kliknięciu przez człowieka i odbiór tekstu | Bez dostępu do tokena, całego arkusza, API gospodarza i haseł |
| Pulpit | TigerVNC + noVNC, wejście myszą i klawiaturą, otwieranie okien, transfer plików | Same piksele nie potwierdzają semantycznego stanu aplikacji. Brak ogólnodostępnego wykonawcy kliknięć |
| Dokumenty | `./pagevm report` pobiera wiersze z karty, sprawdza sumę, tworzy FODT. Lokalny LibreOffice potrafi wygenerować ODT i PDF | Grafika i prywatna notatka nie są kopiowane. Konwersja korzysta z osobnego lokalnego procesu poza Dockerem |

### Konsola strony lekkiej pracowni

```js
const plan = PageVM.plan("otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik")
const result = await PageVM.run(plan)
console.log(result.steps, result.amountCents, result.persisted)
```

Plan ma jedno pole `steps` z 1–12 krokami, także po rozwinięciu skrótów. Przyjmowane są tylko dozwolone parametry. Każdy krok ma pole `op`.

| Operacje | Parametry i efekt |
|---|---|
| `open`, `install` | `app` z katalogu `sheet`, `chart`, `notes`, `terminal`, `timer`, `reader`. Otwarcie pliku korzysta z identyfikatora `p-` i SHA-256. Tylko w kiosku `open` może wybrać `browser` i opcjonalnie `writer` lub `calc` |
| `command` | `text` z komendą do 4000 znaków. Np. `install timer` albo `sum; plot; note` |
| `set_csv` | `text` z dwiema kolumnami, nagłówkiem i do 2000 wierszy. Zalecany średnik, kwota dodatnia lub zero do dwóch miejsc po przecinku. Bez formuł i wielowierszowych pól |
| `import` | `package` zgodne z [PageApp](PORTABLE.md). Import wymaga jawnego uruchomienia HTML |
| `sum`, `plot`, `note`, `speak` | Kwoty w groszach, porównanie malejąco, zapis podsumowania i próba odczytu. Wyłączony głos nie oznacza błędu raportu |
| `demo` | Rozwinięcie do pięciu kroków z [planu przykładowego](examples/raport.plan.json) |
| `list`, `help`, `snapshot`, `rows` | Lista aplikacji, pomoc, bieżące podsumowanie, odczyt par nazwa i kwota w groszach. `rows` przekazuje wszystkie kategorie do klienta |

Pola odpowiedzi obejmują `ok`, `active`, `steps`, `amountCents`, `message`, `persisted`. Flaga zapisu opisuje stan localStorage. Nie potwierdza zapisu pliku na innym urządzeniu. Tablica `rows` pojawia się na żądanie. Przykład aktualizacji bez przesyłania danych poza urządzenie

```js
await PageVM.run({steps:[
  {op:'set_csv',text:'Pozycja;Kwota\nObudowa;160,20\nSterownik;230,40\nZasilanie;59,40'},
  {op:'demo'}
]})
```

### Most HTTP dla własnego klienta pracowni

Uruchom `./pagevm`. Karta powinna wyświetlić „CLI połączone”. Żądania kieruj do dokładnego adresu pętli zwrotnej. Dokument [OpenAPI](openapi.json) wymienia operacje. Reguły dla poszczególnych kroków sprawdzają `server.validate` i wykonawca JS. Własny klient w Pythonie może użyć następującego kodu.

```python
from pathlib import Path
import http.client, json, os

home = Path(os.environ.get("PAGEVM_HOME", Path.home()/".pagevm"/"light"))
port = 8765
key = json.loads((home / f"bridge-{port}.json").read_text())["token"]
conn = http.client.HTTPConnection("127.0.0.1", port, timeout=22)
try:
    payload = json.dumps({"steps":[{"op":"demo"}]}).encode()
    conn.request("POST", "/v1/run", payload, {
        "Content-Type":"application/json", "Authorization":"Bearer " + key})
    reply = conn.getresponse()
    result = json.load(reply)
    if reply.status != 200 or not result.get("ok"):
        raise RuntimeError(reply.status, result.get("error"))
    print(result["amountCents"])
finally:
    conn.close()
```

Prywatny adres startowy zawiera token we fragmencie. Strona usuwa go z paska i przechowuje w sesji. Zachowaj katalog stanu dla swojego użytkownika. Nie uruchamiaj niezaufanych skryptów w tym samym profilu. Brak uprawnienia daje HTTP 403, błędna struktura 400, nieaktywna karta lub zajęte zadanie 409. Przekroczenie 18 sekund oczekiwania na odpowiedź daje 504. Sprawdź stan przed ponowieniem. Kod 200 z `ok:false` oznacza odrzucenie w przeglądarce. Nie zakładaj jednokrotnego wykonania po zerwaniu połączenia. Prywatne operacje `next` i `ack` służą wyłącznie karcie wykonawczej. Nowe zlecenie wybudza oczekujące zapytanie. Osobny klient nie powinien ich używać.

## Jak rozszerzać

Przykład [wycena.html](examples/wycena.html) odbiera `pagevm.total.v1` z polami `amountCents` i `currency` równym PLN. Rodzic akceptuje `pagevm.result.v1` z tekstem do wyświetlenia z aktualnej ramki i sprawdza jej źródło. Treść wyniku nie jest wykonywana jako plan. Ramka ma nieprzezroczyste pochodzenie. Wysyłana jest tylko zatwierdzona kwota. Ograniczenia iframe i polityki CSP nie zastępują izolacji komputera. Nie używaj nieznanego kodu.

Dla kolejnej aplikacji zdefiniuj jawne operacje, uprawnienia do skutków, limit czasu, zakres danych i warunek sukcesu. Na pulpicie działają już adaptery PyUNO, Playwright, PTY i Tesseract dla zadań na tabeli wydatków. Nie są one ogólnym interfejsem sterowania dowolnym oknem przez most `/v1/`.

Zakres `scope://pagevm.com/pagevm/light/local` oraz adres `service://pagevm.com/pagevm/light/local/actions` są lokalnymi identyfikatorami. Nie zastępują uwierzytelnienia. [Integracje z usługami](INTEGRACJE.md) mają osobne granice zaufania.
