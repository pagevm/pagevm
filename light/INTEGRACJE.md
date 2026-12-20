# PageVM Light · planowanie i usługi

Podstawowy przepływ nie wymaga konta. W katalogu wydania uruchom poniższe polecenie z Pythonem 3.10 lub nowszym. Wybierz nową nazwę pliku, ponieważ przekierowanie powłoki nadpisuje istniejący plik.

```sh
./pagevm connect plan 'Otwórz arkusz, policz sumę, narysuj wykres, zapisz notatkę i odczytaj wynik.' > plan.json
cat plan.json
```

Wynik zawiera tylko kroki do przejrzenia. Ich wykonanie wymaga oddzielnej decyzji. Przy aktywnej karcie podłączonej do lokalnego serwera PageVM i przygotowanym arkuszu użyj `./pagevm run plan.json`. Arkusz, wykres i notatnik korzystają ze wspólnego stanu. Synteza podsumowania zależy od obsługi głosu i może wymagać interakcji w karcie. Terminal obsługuje ograniczony język poleceń.

```json
{"steps":[{"op":"open","app":"sheet"},{"op":"sum"},{"op":"plot"},{"op":"note"},{"op":"speak"}]}
```

Lokalny parser rozpoznaje również „otwórz terminal”, „otwórz notatnik”, „otwórz wykres”, „zsumuj”, „zrób wykres”, „zapisz w notatniku” i „przeczytaj wynik”. Rozdziel kroki przecinkiem lub słowem „potem”, „następnie” albo „i”. Nieznany krok zatrzymuje planowanie.

## Co sprawdzić w CLI

| Polecenie | Zakres |
|---|---|
| `./pagevm connect` | Lista źródeł i dozwolonych operacji, bez sieci |
| `./pagevm connect metadata all` | Pięć anonimowych odczytów HTTPS dla czterech integracji publicznych |
| `./pagevm connect metadata cotutorial` | Jedna usługa. Inne nazwy to `lockerless`, `personauth` i `oqllm` |
| `./pagevm connect metadata tellmesh` | Wyłącznie lokalny panel na komputerze uruchamiającym CLI. Pomijany przez `all` |
| `python3 -B -m unittest test_connectors` | Testy offline, w tym odrzucenie przekierowań, nieznanych operacji i nadmiarowych pól |

Polecenie `metadata` pokazuje wybrane pola kontraktu, bez prywatnych danych sesji i bez logowania. Kod 0 oznacza poprawny odczyt. Sprawdź również pola `same_version`, `healthy` lub listę rozpoznanych operacji. Kod 1 wskazuje nieudany odczyt przynajmniej jednej usługi, kod 2 oznacza odrzucony plan albo błąd użycia CLI.

## Opcjonalny plan przez OQLLM

Operator udostępnia procesowi CLI zmienne środowiskowe `PAGEVM_OQLLM_KEY` i `PAGEVM_OQLLM_MODEL` dla zweryfikowanego modelu tekstowego. Wybierz klucz z minimalnym zakresem. Nie umieszczaj go w pliku aplikacji, w JSON ani w treści polecenia. Po przejrzeniu treści można jawnie wysłać ją za pomocą `--send`. Wywołanie może być płatne.

```sh
./pagevm connect plan 'Pokaż sumę w arkuszu i przygotuj wykres' --send > propozycja.json
```

Klient wysyła instrukcję klasyfikacji, opis użytkownika do 500 znaków, identyfikator modelu i ustawienia generacji na `POST https://api.oqllm.com/v1/chat/completions`. Nie dołącza arkusza, plików ani obrazu ekranu. Nie podawaj informacji poufnych w opisie. Filtr wykrywa tylko wybrane wzorce, a powłoka może zachować historię. POST wymaga bezpośredniego HTTPS, z wyłączoną obsługą pośredniczącego proxy systemowego i przekierowań.

Odpowiedź może zawierać od 1 do 12 kroków. Dla `open` dozwolone są wyłącznie `sheet`, `chart`, `notes` i `terminal`. Pozostałe dozwolone operacje to `sum`, `plot`, `note` i `speak`, wszystkie bez argumentów. Próba importowania plików, instalacji, wykonania komendy lub wywołania narzędzia przez model kończy się odrzuceniem całości. Przejrzyj kolejność kroków i cel przed użyciem `run`.

## Weryfikacja z 20 grudnia 2026

Wykonano anonimowe GET do publicznych dokumentów. Testy ścieżki POST korzystały z odpowiedzi przykładowych. Nie używano rzeczywistych kluczy, mikrofonu, kont ani prywatnych danych. Wnioski o starszych adapterach wynikają z przeglądu źródeł DEV.4. Lekki klient nie uruchamia automatycznie tych usług PHP.

| Usługa i źródło | Wynik i ograniczenie | Proponowane połączenie |
|---|---|---|
| [CoTutorial](https://api.cotutorial.com/) · [OpenAPI](https://api.cotutorial.com/openapi.json) | Wersja 0.9.0. Deklaruje `GET /v1/templates` oraz POST do `/v1/tutorials/plan`, `/v1/tutorials/verify`, `/v1/runs` i `/mcp`. Dla planu i weryfikacji publiczny opis nie precyzował schematu ciała żądania. | Po uzgodnieniu formatu przekształcić zatwierdzony plan PageVM w instrukcję i porównać osiągnięty stan z oczekiwanym. Wysyłanie wyników i zapis lekcji pozostają do wdrożenia. |
| [PersonAuth](https://personauth.com/.well-known/openid-configuration) · [OIDC](https://github.com/personauth/docs/blob/main/docs/oidc.md) · [CLI](https://github.com/personauth/docs/blob/main/docs/device-grant.md) | Potwierdzono `/oauth/authorize`, `/oauth/token`, `/oauth/userinfo`, PKCE S256 i `/oauth/device`. W DEV.4 `lib/auth.php` zakładał konkretny zarejestrowany adres powrotny `https://user.pagevm.com/auth.php`. | Dla portalu zarejestrować klienta z właściwym adresem powrotu. Dla CLI osobno wdrożyć zatwierdzenie kodu urządzenia. Tożsamość użytkownika nie daje automatycznie praw do pulpitu. |
| [Lockerless](https://lockerless.com/api/v1/contract) · [subdomena API](https://api.lockerless.com/api/v1/contract) · [kontrakt GitHub](https://github.com/lockerless/docs/blob/main/contract/lockerless.api.json) | Domena główna zwróciła wersję 0.17.0 i 36 operacji. Subdomena API zwróciła 0.15.0 i 33 operacje. W DEV.4 `plugins/providers/lockerless` tylko przygotowywał propozycję przekazania zadania. | Przed obsługą poświadczeń wybrać jeden host i sprawdzić kontrakt konkretnej operacji. Docelowo lokalny operator uzyskuje ograniczoną czasowo delegację do wybranej usługi. Do modelu i planu nie trafia sekret. |
| [TellMesh Dashboard](https://github.com/tellmesh/hypervisor-dashboard) · [KVM](https://github.com/tellmesh/urikvm-docker) | GET głównego adresu [api.tellmesh.com](https://api.tellmesh.com/) zwrócił 503 w środowisku testowym. Podobnie jak `lib/services.php` z DEV.4, klient obsługuje lokalne GET do `http://127.0.0.1:8788/health` i `/capabilities`. Odpowiedzi panelu sprawdzono na danych przykładowych. | Użyć listy zapytań tylko do odczytu do obserwacji procesów. Przekazywanie sterowania przez KVM wymaga rzeczywistego agenta i osobnego uprawnienia. Publiczny przykład Docker działa w trybie symulacji. |
| [OQLLM OpenAPI](https://api.oqllm.com/openapi.json) · [modele](https://api.oqllm.com/v1/models/) | Wersja 0.3.0. Potwierdzono deklarację czatu oraz POST do `/v1/speech/transcribe` i `/v1/speech/synthesize`. Publiczny katalog pokazał `oqlos/system-one-router` i `poa/v1`. Wzorem DEV.4 oba identyfikatory są odrzucane, bo nie potwierdzono trybu wyłącznie tekstowego. | Do planowania użyć udostępnionego przez operatora modelu tekstowego. Zdalne STT i TTS wymagają osobnego zakresu `voice` oraz zgody na przekazanie audio lub tekstu. Klient nie wysyła nagrań. |
