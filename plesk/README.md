# PageVM na Plesku

**Katalog publiczny to `pagevm/plesk/httpdocs`.** ZIP zawiera gotową stronę, model ONNX, biblioteki uruchomieniowe, Vosk z polskim modelem mowy oraz cały silnik ZetaOffice w `local/vendor/`. Na serwerze nie potrzeba bazy danych, Dockera, procesu Node ani dostępu do zewnętrznego API. Urządzenie użytkownika wykonuje zadania w przeglądarce.

## Sprawdzenie przed wdrożeniem

Rozpakuj ZIP do nowego katalogu. W katalogu `pagevm` uruchom PHP CLI 8.1 lub nowsze.

```sh
php bin/verify.php --all
php -S 127.0.0.1:8080 -t plesk/httpdocs plesk/bin/router.php
```

Pierwsze polecenie sprawdza sumy SHA-256, parę modelu i słownika, kompletność silnika, polski model mowy, gramatykę oraz pliki publiczne. Wykonaj je przed zmianą wyników benchmarków. Drugie uruchamia lokalny podgląd. Otwórz [PageVM Local](http://127.0.0.1:8080/local/), kliknij **Zainstaluj z pakietu** i poczekaj na gotowość. Do tej instalacji na własnym komputerze wystarcza rozpakowany ZIP i działający serwer lokalny.

## Publikacja

1. W Plesku skonfiguruj osobną domenę z HTTPS. Ustaw katalog dokumentów na `pagevm/plesk/httpdocs` lub skopiuj wyłącznie zawartość `plesk/httpdocs/` do katalogu domeny. Zachowaj ukryty plik `.htaccess` oraz cały folder `local/vendor/` z `ready.json`. Źródła, ZIP i narzędzia administracyjne trzymaj poza przestrzenią WWW.
2. Jeśli pliki statyczne obsługuje nginx, dodaj [dyrektywy dla domeny](nginx.conf) w ustawieniach Apache i nginx. Sprawdź konflikty z istniejącymi regułami. Pełny fragment przekierowuje `/` do `/local/`. Na istniejącym portalu użyj tylko reguł `/local` i `/local/`, zachowując obecną stronę główną.
3. Dla Apache 2.4 wymagane są moduły rewrite, headers, mime i dir oraz uprawnienia do `.htaccess`. Gdy polegasz na regułach Apache, wyłącz w nginx bezpośrednią i inteligentną obsługę plików statycznych.
4. Odwiedź `https://twoja-domena/local/`. Wybierz **Zainstaluj z pakietu**. Przeglądarka pobierze silnik z Twojej domeny. Kliknij **Zleć zadanie** i wykonaj [przykład z arkuszem i PDF](../local/README.md). Przed aktualizacją poproś użytkowników o pobranie dokumentów i zamknięcie kart. Zweryfikuj nowy katalog, zanim przełączysz wersję.

## Polecenia głosowe offline

Pierwsza instalacja potrzebuje ok. 334 MB na zasoby w przeglądarce, w tym 59 MB na Vosk z polskim modelem. Zostaw zapas na profil, pamięć podręczną i wyniki. Service Worker pobiera skrypty mowy, model i próbki z tej samej domeny. Przed aktywacją sprawdza poprawność obu plików Vosk. Opublikuj `local/vendor/vosk.js` oraz `local/vendor/pl-0.22.tar.gz` w niezmienionej postaci. Wyłącz przekształcenia skryptów i archiwum przez proxy lub CDN. Typ archiwum to `application/gzip` bez dodatkowego `Content-Encoding`. Model ma pozostać spakowany przy odbiorze.

Po instalacji zamknij wszystkie karty strony. Wyłącz sieć i wróć do `/local/` w tym samym profilu. Otwórz **Zleć zadanie** i **Nadaj uprawnienia**. Zaznacz tworzenie dokumentów oraz wykonywanie rozpoznanych poleceń głosowych. Ustaw limity i wybierz **Włącz autonomię**. Użyj próbki **ODS + PDF**, potem **Odmowa**. Pierwsza tworzy dokumenty bez kolejnego potwierdzenia, drugą aplikacja powinna zatrzymać. Próbki i lokalne pliki WAV działają bez dostępu do mikrofonu. Własne nagranie wymaga osobnego zezwolenia przeglądarki na mikrofon. Polityka serwera nie może wtedy zabraniać mikrofonu dla własnej domeny.

Zakres i limity dotyczą konkretnej sesji użytkownika. Nie używaj próbek od nieznanych osób z aktywnymi uprawnieniami. Po zakończeniu pobierz wyniki i wybierz **Wyłącz autonomię**. Publiczny serwer udostępnia pliki aplikacji. Nie wystawiaj interfejsu pulpitu Docker ani noVNC na tej domenie.

## Diagnostyka

| Objaw | Gdzie sprawdzić |
|---|---|
| 404 dla `/local/` | Katalog domeny musi zawierać `local/index.html`. |
| Brak opcji instalacji z pakietu | Przy pierwszym wejściu sprawdź dostępność `local/vendor/ready.json` oraz pięciu plików wymienionych w `local/assets.json`. |
| Brak izolacji strony | `crossOriginIsolated` powinno zwrócić `true`. Sprawdź nagłówki `Cross-Origin-Opener-Policy: same-origin` i `Cross-Origin-Embedder-Policy: require-corp`. |
| Błąd ładowania modelu | `.mjs` i `.js` wymagają typu JavaScript, `.wasm` typu `application/wasm`, `.onnx` typu `application/octet-stream`. Brakujące pliki powinny zwracać 404. |
| Nieudana instalacja offline | Sprawdź wolne miejsce, sumy SHA-256, dostępność pięciu plików WAV, Vosk i poprawne typy MIME. Upewnij się, że serwer nie podmienia brakujących plików na HTML. |
| Niedostępny mikrofon | Sprawdź HTTPS, uprawnienie do nagrywania i nagłówek Permissions-Policy. Możesz użyć przygotowanego WAV. |
| Nieaktualna wersja | Sprawdź buforowanie `/local/sw.js` oraz zakres Service Workera głównego portalu. |

## Powtórzenie testów

Z głównego katalogu `pagevm` uruchom `python3 -B plesk/tests/check_integrity.py`. Test wprowadza uszkodzenia jedynie w swojej kopii tymczasowej. Do sprawdzenia uruchomionego na porcie 8080 serwera PHP użyj `python3 -B plesk/tests/smoke.py`. Dwa testy przeglądarkowe wymagają Playwright i Chromium. Możesz wskazać binarkę zmienną `PAGEVM_CHROMIUM`.

- `python3 -B plesk/tests/onnx_browser.py` sprawdza zainicjowanie planera na działającym serwerze oraz odmowę przy podmianie danych.
- `python3 -B plesk/tests/sw_voice.py` uruchamia własny serwer PHP na wolnym porcie, sprawdza odrzucenie uszkodzonej kopii modelu i odczyt 11 zasobów mowy oraz autonomii przez Worker po zatrzymaniu serwera i wyłączeniu sieci w kontekście Chromium.

[Wyniki kontroli](tests/results.json) dotyczą samodzielnych serwerów PHP, nginx i Apache na Linuksie. Nie obejmują produkcyjnego panelu Plesk ani konfiguracji TLS. Zobacz [ustawienia serwerów WWW w Plesku](https://docs.plesk.com/en/administrator-documentation/website-management/web-servers/apache-and-nginx-webservers/apache-and-nginx-settings/).
