# PageVM 0.16.0-dev.4 jako platforma automatyzacji

**Czy po uruchomieniu Tiger działa jedno API dla wszystkich aplikacji? Nie.** W DEV.4 działają oddzielne interfejsy pulpitu, laboratorium sterowania, Studio i generatora SVGDoc. Każdy ma własny model sesji. Zestawienie dotyczy pełnego wydania DEV.4. Ścieżki są względne wobec jego katalogu `pagevm/`. Wersja odchudzona może udostępniać tylko część tych modułów.

## Pulpit, terminal i mowa

| Obszar | Punkt wejścia w DEV.4 | Co można zrobić i gdzie kończy się obsługa |
|---|---|---|
| GUI w Dockerze | `sh Tiger.sh`, `desktop/tiger/server.py`, `desktop/tiger/tiger.mjs` | Jeden podgląd noVNC na `127.0.0.1:6083`. WebSocket `/rfb/{klucz}` przenosi obraz i zdarzenia. Adres sesji daje kontrolę nad ekranem. Klient widzi piksele, bez drzewa elementów aplikacji. |
| Wewnętrzne GUI | `desktop/tiger/desk.py`, `desktop/tiger/desk.mjs` | Kiosk w kontenerze używa `ws://127.0.0.1:8081/view/{aplikacja}/{token}`. Lista obejmuje `writer`, `calc` i `browser`. Każdy dostaje odrębny ekran TigerVNC. Ten adres pozostaje wewnątrz kontenera. Brakuje operacji typu „przeczytaj komórkę” lub „zapisz dokument”. |
| Pliki | `sh Tiger.sh wgraj raport.odt`, `sh Tiger.sh odbierz` | Import do `/home/pagevm/Wejscie`, eksport ukończonych plików z głównego poziomu `Downloads`. Wgranie programu nie instaluje jego zależności. Wolumin Dockera i przeglądarkowy OPFS z `public/disk.mjs` mają osobne cykle życia. |
| TUI Linuksa | `public/linux.mjs` → `bootLinux(onData, memoryMiB, files)` | Buildroot w v86 ma konsolę szeregową. Zwrócony obiekt udostępnia `send(text)`, `pull(name)` i `stop()`. Pliki trafiają do pamięciowego `/mnt`. Polecenia dotyczą tego gościa. Nie sterują powłoką hosta ani kontenerem Tiger. |
| Kod i dane | `public/runtime.mjs` → `startVM({engine:'python'})` lub `sqlite` | Metody `run(code, files, mounts)` i `stop()`. Wydzielony iframe i worker, Pyodide lub SQL.js. Pełny dostęp do komputera użytkownika pozostaje poza zakresem. |
| VUI w Studio | `public/media.mjs` → `dictate`, `say`, `settings`. Moduł `public/voice/live/index.mjs` | Vosk WASM, `guardedGrammar`, `recognizeChecked`, `listenChecked`, synteza systemowa lub eSpeak. Mikrofon wymaga zgody i HTTPS lub localhost. Transkrypcja jest szkicem. Sam kanał RFB w Tiger nie przekazuje mikrofonu klienta. |
| OCR i kliknięcia | `plugins/vision-assist/index.mjs` → `inspect(blob, rect, options)`, `station/route.mjs` → `Viewer.call` | OCR wskazuje kandydatów na wycinku. Stacja obsługuje `capture`, `click`, `key` po uzyskaniu zgody. Wymaga współpracującej ramki PageVM z obsługą komunikatów. Samo otwarcie widoku Tiger na tym samym porcie nie wystarcza. |
| Aktywna karta | `plugins/browser/manifest.json` | Osobno instalowany dodatek MV3 z `activeTab` i `scripting`, odczyt widocznych celów i zatwierdzenie kliknięcia. Tiger domyślnie uruchamia Chromium z wyłączonymi rozszerzeniami. |

## HTTP, MCP i praca zespołowa

| Uruchomienie | Operacje | Ograniczenia |
|---|---|---|
| Serwis PHP z katalogiem głównym `public/` | `GET /api/v1.php?op=health`, `GET /api/v1.php?op=catalog&q=csv`, `POST /api/v1.php?op=plan`. Specyfikacja w `public/api/openapi.json`. | Jeden publiczny zasób OpenAPI. Plan przyjmuje JSON z polami `prompt`, `id`, `files` do 32 KiB. Tablica plików zawiera nazwy. Serwis podpowiada konfigurację lub adres startowy. Sam nie uruchamia aplikacji. |
| Studio PHP | `GET /api.php?action=me`, `catalog`, `read`, `history`, `members`. POST m.in. `generate`, `publish`, `update`, `invite`, `accept`, `restore`, `revoke`. | Zapisy wymagają sesji, zgodnego Origin, nagłówka X-CSRF i JSON. Generowanie z modelem wymaga konta i konfiguracji dostawcy. `POST /services.php?action=inspect` w pełnym wdrożeniu sprawdza usługi Heyasa i Tellmesh. Router deweloperski Tiger pomija ten plik PHP. |
| Sesje na żywo Studio | `POST /live.php?action=…` z `create`, `join`, `grant`, `status`, `ticket`, `send`, `poll`, `leave`. Szczegóły w `studio/docs/LIVE_API.md`. | Gospodarz i jeden gość. Zaproszenie, członkostwo i zgoda na sterowanie to osobne decyzje. Pokój Studio nie daje automatycznie dostępu do lokalnego noVNC Tiger. |
| `node control/cli.mjs serve` lub `node control/cli.mjs mcp` | Na porcie 8897 dostępne są `GET /schema` oraz POST do `/query`, `/dsl`, `/suggest`. MCP przez stdio udostępnia `nl_ask`, `validate_dsl`, `suggest_options`. | Planowanie i walidacja. Wykonanie wymaga oddzielnego adaptera. W `control/dom.mjs` to trzy widoki demonstracyjne. Komenda `date` w tym przykładzie korzysta z JavaScript. |
| `python3 pagevm.py --open` i `python3 fleet/cli.py NAZWA` | Lokalny broker 8127 przyjmuje POST do `/open`, `/pair`, `/poll`, `/send`, `/ack`, `/status`, `/close`. Tryb `--machine N=PORT` uruchamia osobny most VNC. | Kod jednorazowy paruje stację. Nagłówek `X-PageVM` rozróżnia CLI i przeglądarkę. Potwierdzenie `preview` dotyczy podglądu szkicu. Nie jest dowodem wykonania. Stacja 3 używa portu 6083 i koliduje z domyślnym Tiger na tym samym hoście. |
| `sh pagevm doctor` oraz `sh pagevm svg --demo -o Start.svg` | Generator Linuksa w SVGDoc i polecenia `inspect`, `verify`, `compact`, `delta`, `expand`, `history`, `checkout`. | Zapisane pliki, profile i migawki mają określony format. CLI nie odtwarza instalacji EXE, APK ani aplikacji macOS na innym systemie. |

## Próba i wnioski

W trakcie audytu porównałem kluczowe pliki z archiwum DEV.4. Lokalnie polecenie `node control/cli.mjs ask 'Otwórz kalkulator i oblicz siedem razy osiem'` zwróciło dwa kroki, `open` i `calc`. Funkcja `mcpChannel()` po inicjalizacji zwróciła wersję protokołu 2025-11-25 i trzy narzędzia. Są to próby planera. Pozostałe interfejsy opisano na podstawie kodu wydania, bez wywoływania zewnętrznych usług.

Do wspólnego sterowania potrzebne są wykrywanie możliwości każdej aplikacji, identyfikator celu i wersji widoku, uprawnienie do konkretnej operacji, rozróżnienie podglądu od wykonania oraz sprawdzenie wyniku. Dla arkusza warto użyć API dokumentu i zweryfikować wartość komórki. Dla strony warto sprawdzić DOM, a dla terminala kod zakończenia i plik wyjściowy. OCR pozostaje przydatny tam, gdzie aplikacja udostępnia tylko obraz. Wysyłka danych poza urządzenie i zmiany w udostępnionym projekcie wymagają oddzielnych zasad.
