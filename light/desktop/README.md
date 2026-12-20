# PageVM Light w Chromium przez noVNC

Uruchamiaj polecenia w rozpakowanym katalogu `pagevm`. Potrzebujesz powłoki POSIX, Dockera z Compose v2 z obsługą `up --wait`, kontenerów linuksowych i jądra ze wsparciem dla przestrzeni nazw użytkownika. Pierwsze budowanie pobiera obraz z Docker Hub i pakiety z Debiana. Nie musisz instalować Pythona, PHP, npm ani LibreOffice na hoście.

## Sterowanie bez potwierdzania każdego planu · dev.4

Uruchom pulpit z obsługą głosu i zamkniętym wyjściem przeglądarki do internetu.

```sh
PAGEVM_INTERNET=0 sh Tiger.sh --auto
```

Przy pierwszej budowie Docker nadal potrzebuje dostępu do źródeł obrazu, pakietów, PyPI i modelu Vosk. Po przygotowaniu obrazu do pracy na lokalnych danych nie potrzeba usług rozpoznawania mowy ani zewnętrznego LLM. Samo `--auto` udostępnia wykonawcę. Zakres pracy bez zatwierdzeń określasz w panelu.

1. Otwórz prywatny adres noVNC. Zaimportuj CSV albo zostaw pięć domyślnych pozycji o sumie 1400 zł.
2. W sekcji **Zleć zadanie** wybierz **Nadaj uprawnienia**. Do pierwszej próby zaznacz **Twórz ODS, ODT oraz PDF** oraz **Wykonuj rozpoznane polecenia głosowe**. Ustaw trzy zadania, 30 minut, pięć wierszy i 1400 zł na zadanie. Zostaw wyłączone OCR.
3. Kliknij **Włącz autonomię**. W części z nagraniami wybierz **ODS + PDF**. Ten przycisk od razu zleca wykonanie przykładu. Vosk rozpoznaje nagranie, a ONNX sprawdza jego plan. Wykonawca zapisze ODS, ODT, PDF, zapis terminala, WAV i dziennik w archiwum. Poczekaj na **Zweryfikowano**.
4. Spróbuj próbki **Suma + OCR**. Przy wyłączonym OCR panel powinien zatrzymać całe zlecenie. Próbka **Odmowa** sprawdza odrzucenie niedozwolonej wypowiedzi.
5. Użyj **Wyłącz autonomię**. Aby uruchomić audyt, ponownie nadaj uprawnienia, tym razem do głosu i **Uruchamiaj Chromium i OCR, zapisuj obraz PNG**. Wybierz **Suma + OCR**. Wyniki terminala, strony i odczytu obrazu powinny się zgadzać. Zaznaczenie zarazem dokumentów i OCR udostępnia też pełny raport.
6. Pobierz **Dziennik sesji** przez **Pobierz dziennik**. Następnie wyłącz autonomię i na hoście wykonaj `sh Tiger.sh odbierz`. Sprawdź zawartość otrzymanego ZIP. W archiwum mogą znaleźć się także wcześniejsze pobrania. Po zapisaniu pracy zakończ pulpit przez `sh Tiger.sh stop`.

W trybie automatycznym polecenia tekstowe uruchamia przycisk **Wykonaj**. Przyciski **Suma** i **OCR** przy polu tekstowym tylko wypełniają to pole. Przyciski w sekcji nagrań rozpoczynają wykonanie. W trybie ręcznym wpisz „Zapisz arkusz ODS, potem utwórz dokument PDF”, kliknij **Pokaż plan**, sprawdź kwotę oraz operacje, a następnie **Zatwierdź i wykonaj**.

### Własne nagranie

Na hoście wyślij plik do pulpitu poleceniem `sh Tiger.sh wgraj zadanie.wav`. W aktywnej sesji z zezwoleniem na głos wybierz **Wczytaj WAV** i wskaż `/home/pagevm/Wejscie/zadanie.wav`. Wybór pliku uruchamia rozpoznanie. Panel przyjmuje do 4 MiB i 0,3–20 s dźwięku mono lub stereo. Najprościej przygotować WAV mono PCM 16-bit 16 kHz. Wypowiedz jedną pełną frazę bez dodatkowych słów. [Gramatyka](../../local/grammar.json) wymaga słowa „koniec”.

| Polecenie głosowe | Dostępność |
|---|---|
| „komputer policz sumę koniec” | Pulpit i Local |
| „komputer zapisz arkusz i przygotuj dokument koniec” | Pulpit i Local z tworzeniem dokumentów |
| „komputer policz sumę i sprawdź ekran koniec” | Pulpit z OCR |
| „komputer przygotuj dokument i tabelę dla biura koniec” | Local z DOCX i XLSX |

noVNC przesyła obraz i sterowanie. Aby mówić bezpośrednio do mikrofonu urządzenia, użyj [PageVM Local](../../local/README.md) i opcji **Nagraj polecenie**. Na pulpicie wynik mowy syntetycznej to `result.wav` w ZIP. Próbki syntetyczne nie rozstrzygają jakości rozpoznawania głosu człowieka w hałasie.

### Uprawnienia i przerwanie pracy

Każdy, kto steruje tą sesją noVNC, może skorzystać z uprawnień lub nadać nowe. Rozpoznanie głosu nie sprawdza tożsamości mówiącego. Zachowaj adres i pliki dla siebie. [Limity wykonawcy](../runner/README.md) dotyczą interfejsu kiosku. Pulpit przyjmuje pojedyncze zadanie na raz. W czasie pracy nie zmieniaj okien używanych przez wykonawcę. Wyłączenie autonomii blokuje nowe zlecenia z tej sesji. Już przyjęta praca może się zakończyć.

Po utracie połączenia sprawdź stan i `Downloads` przed ponowieniem. Archiwa z panelu mają nazwę `pagevm-router-<requestId>.zip`. Po odświeżeniu strony serwer może mieć jeszcze poprzednie uprawnienie. W takim przypadku możesz nadać nowy zakres zastępujący poprzedni i wyłączyć autonomię. Interfejsy `/slm/` oraz `/task/` działają w kiosku. Wdrożenie strony Local na Plesku nie daje dostępu do pulpitu Docker.

## Gotowe plany i starszy przykład głosowy z CLI

Wykonaj `sh Tiger.sh --demo`. Ten przykład rozpoznaje starsze nagranie „uruchom raport”. Polecenia CLI działają z uprawnieniami operatora Dockera, niezależnie od limitów panelu. Skrypt uruchomi wariant z pakietem biurowym i automatyką, a po kontroli gotowości zleci przetworzenie pliku demonstracyjnego. Jeżeli trwa wcześniejsza sesja innego profilu, zapisz dokumenty i wykonaj `sh Tiger.sh stop` przed zmianą. Pełny profil wymaga podczas pierwszej instalacji również PyPI oraz serwera modeli Vosk. Wymaga więcej zasobów niż sam pulpit.

| Cel | Polecenie w katalogu głównym |
|---|---|
| Pulpit z przyciskiem wykonawcy | `sh Tiger.sh --auto` |
| Przykład głosowy na działającym pulpicie z wykonawcą | `sh Tiger.sh zadanie` |
| Własny CSV w tym samym profilu | `sh Tiger.sh zadanie dane.csv report` |
| Tworzenie plików bez dodatkowego Chromium | `sh Tiger.sh zadanie dane.csv documents` |
| Sprawdzenie kwoty na obrazie bez uruchamiania UNO | `sh Tiger.sh zadanie dane.csv audit` |
| Sama suma w terminalu i nagranie WAV | `sh Tiger.sh zadanie dane.csv total` |

[Format danych, zapis, błędy i testy](../runner/README.md)

## Start

Wybierz jedno z poniższych poleceń.

| Potrzeba | Polecenie |
|---|---|
| PageVM i druga przeglądarka | `sh light/desktop/launch.sh` |
| Dodatkowo LibreOffice Writer i Calc | `sh light/desktop/launch.sh --office` |
| Wypisanie linku bez otwierania okna | `sh light/desktop/launch.sh --no-browser` |
| Bez wyjścia HTTPS dla przeglądarki | `PAGEVM_INTERNET=0 sh light/desktop/launch.sh` |
| Inny port lokalny | `PAGEVM_PORT=6100 sh light/desktop/launch.sh` |

Skrypt wyświetli prywatny adres z fragmentem po znaku `#`. Użyj go w całości. Pojedynczy widz ma kontrolę nad sesją. Polecenie `sh light/desktop/launch.sh link` ponownie wypisze adres. Dla niestandardowego portu podaj ten sam `PAGEVM_PORT`. Nie udostępniaj adresu innym osobom ani nie publikuj portu w sieci. Po zatrzymaniu i ponownym starcie powstaje nowy klucz.

Otwórz katalog aplikacji w PageVM i wybierz Chromium, Writer lub Calc. Pełny ekran ułatwia pracę z oknami. „Wróć do PageVM” ukrywa bieżący ekran, aplikacja pracuje dalej. Gdy zabraknie RAM, zapisz dokumenty i zamknij nieużywaną aplikację z jej własnego menu. Przed zmianą wariantu, sieci lub portu zapisz pracę i wykonaj `sh light/desktop/launch.sh stop`. Kolejny start może korzystać z `--office` albo `PAGEVM_OFFICE=1`.

## Dokument w obu kierunkach

1. Uruchom wariant `--office`.
2. Na hoście wykonaj `sh light/desktop/launch.sh wgraj raport.odt`. Polecenie odrzuca dowiązania i nie nadpisuje pliku o tej samej nazwie.
3. W aplikacji Writer wybierz **Otwórz** w pasku PageVM i wskaż `/home/pagevm/Wejscie/raport.odt`. Przycisk przesyła Ctrl+O bezpośrednio do aplikacji. Jeśli przeglądarka przechwytuje skróty, używaj przycisków lub menu LibreOffice.
4. Wybierz **Plik → Zapisz jako** i umieść kopię w `/home/pagevm/Downloads`. Kolejne zmiany zapisuj przyciskiem **Zapisz**. Sprawdź rezultat w programie, ponieważ wysłanie Ctrl+S nie potwierdza zapisu.
5. Na hoście wykonaj `sh light/desktop/launch.sh odbierz`. Archiwum `out/pobrane-…/pliki.zip` zawiera wszystkie ukończone zwykłe pliki bezpośrednio w Downloads, w tym przykłady biurowe, jeśli są obecne. Skrypt pomija katalogi, dowiązania i pliki ukryte. Zanim udostępnisz ZIP, sprawdź jego zawartość.

Wolumin `pagevm-light_workspace` zachowuje katalog domowy, konfiguracje, profile, pobrane i wgrane pliki. `stop` pozostawia wolumin. Druga przeglądarka próbuje ponownie otworzyć poprzednie karty. Nie zakładaj zachowania aktywnych połączeń, stanu RAM, niezapisanych zmian ani logowań. Wykonuj kopie plików niezależnie od woluminu.

## Co zajmuje miejsce i jak to mierzyć

Wszystkie warianty korzystają ze wspólnej warstwy Debian slim z Chromium, TigerVNC i biblioteką WebSocket z Debiana. Wariant biurowy dodaje Writer i Calc. Wariant automatyczny rozszerza go o Playwright, Vosk, model PL, Tesseract, eSpeak NG i python3-uno. Bramka współdzieli obraz pulpitu. Źródła PageVM i noVNC są montowane tylko do odczytu. Budowanie nie kopiuje całego repozytorium. Dodatkowe aplikacje i ekrany X uruchamiają się przy otwieraniu. Chromium otrzymuje limity 16 i 8 MiB odpowiednio dla pamięci podręcznej dysku i mediów kiosku oraz 32 i 16 MiB dla drugiego profilu. Pliki, profil i inne magazyny przeglądarki mogą rosnąć niezależnie.

Włącz wybrany widok i pozostaw go aktywnym na czas pomiaru. Etykieta identyfikuje etap, nie uruchamia aplikacji. Zrób trzy powtórzenia w takich samych warunkach, oddzielając rozruch od pomiarów po rozgrzaniu. Po otwarciu drugiego Chromium sprawdź izolację obu przeglądarek i uruchom pomiar.

```sh
sh light/desktop/launch.sh oba
sh light/desktop/launch.sh benchmark browser
docker system df -v
```

Dostępne etapy to `home`, `writer`, `calc`, `browser`, `restore`, `work`. Pomiar wymaga cgroup v2. W katalogu `out/pomiar-…` znajdziesz dwie serie 13 próbek co sekundę i sumę w `result.json`. CPU 100% odpowiada jednemu rdzeniowi. `memory_mib_mean` obejmuje pamięć kontenerów z pamięcią podręczną plików. `anonymous_mib_mean` pokazuje osobno pamięć anonimową. Niedostępne PSS ma wartość null. Raport obejmuje bramkę, pulpit i sondy wewnątrz kontenerów. Przeglądarka hosta i narzut Docker Desktop wymagają odrębnego pomiaru. Porównując zajętość dysku, uwzględnij unikatowe i wspólne warstwy obrazów, pamięć procesu budowania oraz wolumin.

## Połączenia i ograniczenia

- Przeglądarka hosta otwiera noVNC przez port `127.0.0.1:6083`. TigerVNC obsługuje ekran kiosku Chromium 1200 × 756. W kiosku działa lokalny PageVM na porcie 8080. Ekrany aplikacji 1200 × 692 są osadzane przez drugi noVNC z portu 8079. Żaden wewnętrzny port VNC, port 8079 ani 8080 nie jest publikowany na hoście.
- Wewnątrz kontenera `http://127.0.0.1:8079/?app=browser` uruchamia dozwoloną aplikację. Wariant biurowy dodaje nazwy `writer` i `calc`. Rodzic odbiera wiadomość `{type:"pagevm.desktop.close"}` i weryfikuje pochodzenie oraz okno. API sterowania hosta `/v1` pozostaje wyłączone w trybie `--internal`.
- Oba Chromium działają jako użytkownik 10001, z profilami oddzielnymi, bez pobierania haseł z hosta. Zasoby kontenera są współdzielone przez aplikacje. Traktuj wolumin jako prywatny. Otwieraj wyłącznie dokumenty, którym ufasz. Podwójne kodowanie obrazu zwiększa opóźnienie. Schowek i audio nie przechodzą przez ten kanał.
- Pierwsza strona drugiej przeglądarki to `https://example.org/` lub pusta karta przy `PAGEVM_INTERNET=0`. Domyślna bramka akceptuje tunele TLS do publicznych hostów na porcie 443. Usługi LAN, lokalne API, zwykłe HTTP i część aplikacji multimedialnych mogą nie działać. Wyłączenie bramki nie usuwa potrzeby wcześniejszego pobrania obrazu i pakietów.
- Użyj `sh light/desktop/launch.sh sprawdz` dla kiosku lub `oba` po uruchomieniu drugiego Chromium. W razie problemu sprawdź `status`, `logs` i [opis seccomp](SECCOMP.md). Polecenie `siec` sprawdza certyfikaty i treść dwóch publicznych witryn przez bramkę. Odświeżenie bazy i pakietów wymaga zatrzymania sesji oraz startu z `--build`. Dla wariantu biurowego dodaj `--office`.

## Testy programistyczne bez kontenerów

W katalogu `pagevm/light/desktop` użyj Pythona 3.11+ z biblioteką `websockets` 15 lub 16. Dodatkowy test `test_embed.py` wymaga Playwright z Chromium oraz wolnych portów 8079 i 8080. Zmienna `PAGEVM_CHROMIUM` może wskazać lokalny program Chromium.

```sh
python3 -B -m unittest -q test_desktop test_netproxy test_isolation
python3 -B test_embed.py
sh -n launch.sh
node --check desk.mjs && node --check tiger.mjs && node --check novnc.mjs
PAGEVM_OFFICE=0 docker compose -f compose.yaml config -q
PAGEVM_OFFICE=1 docker compose -f compose.yaml config -q
PAGEVM_OFFICE=1 PAGEVM_AUTO=1 docker compose -f compose.yaml config -q
```

Testy obejmują bramkę, diagnostykę, opcje uruchamiania, HTTP, WebSocket i transmisję RFB. Test z Chromium otwiera oba klienty noVNC na syntetycznym ekranie RFB, sprawdza piksel, dostępność przycisków, komunikat powrotu do rodzica i przesłanie skrótów otwarcia oraz zapisu. Do potwierdzenia działania TigerVNC, sandboxu i edycji dokumentów na konkretnym hoście wykonaj również procedurę z plikiem, kontrolę `oba` i pomiary po rzeczywistym starcie Dockera.

### Powolne uruchamianie

W dev.4 sprawdzenie gotowości pulpitu ma do 60 s, okres startowy wynosi 300 s, a skrypt startu czeka do 480 s. To górne limity. Po pozytywnej kontroli adres jest dostępny wcześniej. Jeśli rozruch zostanie przerwany, sprawdź stan przez `sh Tiger.sh status` i logi przez `sh Tiger.sh logs`. Po osiągnięciu stanu healthy ponów komendę uruchomienia z tym samym wariantem.
