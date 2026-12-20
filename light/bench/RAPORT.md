> Archiwum dev.1. [Bieżące testy wykonawcy, Compose i biura offline](dev2/README.md)

# PageVM Light • pomiary i granice automatyzacji

20 grudnia 2026 · wydanie 0.17.0-dev.1 · Linux x86_64

**Wniosek.** Do pracy na CSV, przygotowania raportów i osadzania małych aplikacji wystarcza sam HTML. Potrzebę uruchamiania natywnych programów warto rozpatrywać osobno. Do samego eksportu dokumentu wystarczy wygenerowanie FODT. ODT i PDF obsługuje opcjonalny lokalny LibreOffice. Uruchomienie drugiej przeglądarki, pełnego edytora lub programu dostępnego tylko na Linuksie uzasadnia osobny pulpit.

## Skąd bierze się rozmiar

| Badany element | Wielkość i sposób pomiaru |
|---|---|
| Cały poprzedni ZIP | 451 357 656 B. Pulpit.html zajmował 80 540 824 B po kompresji. Każda z dwóch kopii modelu Vosk PL zajmowała 53 162 934 B |
| Zapis po usunięciu powtórzeń | 349 522 476 B. Zachowano 1672 wpisy i 1404 różne treści. Po odtworzeniu SHA-256 całego ZIP zgadza się z wejściem |
| Oszczędność bez zmiany zawartości | 101 835 180 B, czyli 22,56%. Magazyn wymaga odtworzenia przed rozpakowaniem. Nie zmniejsza działającego katalogu |
| Nowy samodzielny HTML | 42 202 B. Zawiera kod, style i przykładowe dane. Bez dużych silników, systemu gościa, noVNC, modeli STT i pakietu biurowego |
| Pracownia z CSV i kalkulatorem | 44 406 B w teście `transfer.py` z `projekt.csv` i `wycena.pageapp.json`. Ilość danych własnych ma znaczenie |

Wariant Light jest osobną dystrybucją z innym zestawem funkcji. Porównanie całej paczki Light z pełnym ZIP nie mierzy skuteczności samej kompresji. Odtwarzalną kompresję pełnego wydania opisują [procedura](../COMPACT.md) i [wyniki](compact.json).

### Koszt warstw systemowych

Rozwiązanie zależności APT dla amd64 na publicznym indeksie Debian trixie/main i stanie bazowym trixie-slim. Zweryfikowano podpis indeksu i wielkości archiwów. To prognoza kosztu pakietów. Brak budowania końcowego obrazu z sieci w tym teście.

| Profil | Pobranie .deb | Przyrost wg Installed-Size |
|---|---:|---:|
| Sam pulpit z Chromium | 220,68 MiB | 819,20 MiB |
| Pulpit z Writerem i Calc | 343,34 MiB | 1249,11 MiB |
| Poprzedni profil Tiger | 348,79 MiB | 1279,17 MiB |

Pominięcie warstwy biurowej daje oszczędność około 123 MiB pobierania i 430 MiB zainstalowanych zależności. Przy pełnym profilu biurowym redukcja w stosunku do poprzedniego wariantu wynosi około 30 MiB. Rzeczywista zajętość dysku zależy także od warstw bazowych, indeksów, systemu plików, danych użytkownika, cache i współdzielenia warstw. Po instalacji sprawdź `docker system df -v`. Zatrzymanie usługi nie usuwa obrazu ani prywatnych danych. [Założenia i wersje](apt-estimate.json).

## Czas pracy bez pulpitu

Chromium headless 158.0.8127.0. Jedna rozgrzewka i 11 pomiarów po oczyszczeniu localStorage. Przeglądarka już działała, bez połączenia z internetem. Domyślne pięć pozycji dawało 1400 zł. Bez prób z rzeczywistym mikrofonem i urządzeniem wyjściowym.

| Zdarzenie | Mediana | p95 metodą najbliższej rangi |
|---|---:|---:|
| Od początku nawigacji do gotowości aplikacji | 42,1 ms | 132,6 ms |
| Plan pięciu kroków i aktualizacja DOM | 2,7 ms | 7,3 ms |
| Ten sam plan wraz z dwiema klatkami requestAnimationFrame | 33,9 ms | 40,0 ms |

W tych próbach nie wystąpiło żadne żądanie sieciowe. Dwie klatki są przybliżeniem czasu prezentacji. To pomiary małego przykładu bez startu procesu Chromium, syntezy audio i przetwarzania przez LLM. [Surowe czasy](browser.json).

**Polecenie CLI.** 11 uruchomień `./pagevm demo` w osobnych procesach po jednej rozgrzewce. Mediana 157,749 ms, zakres 118,919–239,878 ms. Pomiar obejmuje start Pythona, lokalne HTTP, wykonanie w karcie i potwierdzenie. Przy działającym emulatorze w próbie rozwojowej mediana wyniosła 240,613 ms, a dwa wyniki przekroczyły 12 s. Odczyty wykonano w różnym czasie na współdzielonym komputerze, z drobnymi zmianami kodu między próbami. Nie izolują jednej przyczyny. Nie powtarzaj bez sprawdzenia stanu operacji, dla której nie nadeszło potwierdzenie. [Pomiar końcowy](transfer.json) · [Próba przy równoległym obciążeniu](transfer-under-load.json).

**Test A/B serwera.** Złożenie strony z plików źródłowych przy każdym GET porównano z przygotowaniem treści raz przy starcie. Zmieniano kolejność AB i BA w 12 parach po 25 żądań na wariant w każdej parze. 16 żądań rozgrzewki. Wszystkie 616 odpowiedzi miały zgodne treści i wybrane nagłówki. Wariant przygotowany raz był szybszy w 11 z 12 par. Mediany średnich czasów bloku na jedno żądanie wyniosły 1,242 i 0,909 ms. Mediana procentowych redukcji liczonych osobno w parach wyniosła 33,5%. Nie można przypisać takiego przyspieszenia całemu pulpitowi. [Pomiar, budżety, CPU i rozrzut](http-ab.json).

## Docker z TigerVNC i noVNC

Uruchomiono silnik Docker 27.5.1 i Compose 2.26.1 w QEMU TCG z 2 vCPU i 1150 MiB RAM. Zewnętrzny Chromium przez noVNC połączył się z kioskowym Chromium 156. Kliknięcie **Uruchom raport** w obrazie pulpitu wyświetliło wynik 1400 zł. Zakładka Writer otworzyła przez kolejny noVNC rzeczywisty dokument „Próba dokumentu” w LibreOffice. [Kontrola izolacji kiosku](desktop-isolation.json) sprawdziła m.in. UID 10001, flagi, filtry seccomp i zagnieżdżenie PID procesu renderującego.

| Aktywny widok | RAM cgroup łącznie, średnio | Pamięć anonimowa | CPU jako część 1 rdzenia | Wspólny czas obserwacji |
|---|---:|---:|---:|---:|
| [Ekran początkowy](desktop-home.json) | 546,89 MiB | 207,44 MiB | 30,75% | 11,884 s |
| [Otwarty dokument Writer](desktop-writer.json) | 699,88 MiB | 315,86 MiB | 46,44% | 11,402 s |

W tych warunkach różnica wyniosła 153 MiB oraz 15,69 punktu procentowego rdzenia. Każdy etap to jedna seria 13 próbek dla każdej usługi. Suma obejmuje desktop, gateway, sondy i cache plików. Nie obejmuje procesu QEMU ani zewnętrznej przeglądarki. Różnice wynikają również z kolejności etapów i rozgrzewania cache. Te liczby nie są wymaganiami sprzętowymi dla komputera użytkownika.

**Zakres potwierdzenia.** Z powodu braku pełnego dostępu do publicznych rejestrów użyto istniejącego obrazu laboratoryjnego z Chromium 156 i websockets 16, dodatkową ścieżką `/opt` dla biblioteki i nowym kodem pulpitu zamontowanym z plików. Pierwsza próba zgłosiła brak zapisu do katalogu domowego. Pusty wolumin po starszym obrazie miał UID 1000. Wyłącznie w laboratorium ustawiono jego właściciela na 10001 i ponownie uruchomiono kontener. Dockerfile Light tworzy użytkownika 10001 i sprawdza prawo zapisu podczas budowania. Nie zmieniaj w ciemno uprawnień istniejących danych. W kontenerze sprawdzono wczesny wariant interfejsu tej samej wersji, przed dodaniem wykresu do notatnika i eksportu CLI. Końcowy HTML i narzędzia sprawdzono osobno. Nie potwierdzono świeżego budowania Dockerfile z rejestrów, publicznego internetu drugiego Chromium, Calc ani ponownego logowania do zewnętrznych usług. Testy obu klientów noVNC z syntetycznym RFB są odrębnymi testami protokołu.

## Wnioski dla Wellmanifest i dalsze kroki

[wellmanifest/performance](https://github.com/wellmanifest/performance/blob/e11c2adf34c8b28d9f9f45e304796d21b2380e54/docs/PERFORMANCE.md) przydaje się do ustalenia metryki, kosztu, poprawności i warunku rezygnacji z optymalizacji. Wykonano referencyjny audyt statyczny, [wynik](standard.json). Audyt Light zwrócił kod 1 i trzy ostrzeżenia dotyczące podprocesów w ograniczonych pętlach pomiarów i testów. W starszym Tigerze było jedno ostrzeżenie w teście składni. Nie ma potwierdzenia pełnej zgodności ze standardem.

[wellmanifest/sorust](https://github.com/wellmanifest/sorust/blob/01ef9bb1bd0529b1a3d43c28e618d2d16dfbcfb2/README.md) opisuje kompilowane moduły Python/Cython i jądra Rust z ABI C. Taki moduł warto przetestować na profilowanej części skanowania klatek lub przetwarzania OCR w agencie natywnym. Do samodzielnego HTML potrzebna byłaby odrębna kompilacja dla WebAssembly. W tym wydaniu nie dodawano kompilatora ani binariów Sorust. Nie wykonano porównania Rust/Python i nie przypisuje się Sorust żadnego wyniku.

Kolejność dalszych prac według oczekiwanej korzyści

1. Zachować ścieżkę bez pulpitu dla arkuszy, raportów i konwersji dokumentów. Utrzymywać jedną wspólną kopię modeli w pełnym wydaniu. Duże środowiska udostępniać jako osobne zasoby pobierane dopiero na żądanie.
2. Przy częstych operacjach wysyłać wielokrokowy plan albo korzystać z `shell`. Przed rozbudową OCR sprawdzić semantyczne API aplikacji. Zamiast podwójnego kodowania pulpitu rozważyć bezpośrednią sesję dla wybranego okna z osobnym zakresem uprawnień.
3. Na docelowym hoście zbudować oba profile, porównać unikalne warstwy i wykonać po minimum trzy próby dla zimnego startu, rozgrzanej sesji i aktywnej edycji. Zmierzyć rzeczywistą latencję wejścia i odczytu mowy. Dopiero wtedy porównać alternatywne silniki.

## Odtworzenie badań

W katalogu `pagevm` uruchom odpowiednie narzędzia. Do testów UI potrzebny jest Playwright z Chromium lub zmienna `PAGEVM_CHROMIUM` ze ścieżką do Chromium. Test dokumentów wymaga dodatkowo `soffice` i `pdftotext`, a testy pulpitu Pythona 3.11+ i websockets 15 lub 16. Testy zapisują własne wyniki w tym katalogu. Kopię wydania przechowuj osobno.

```sh
(cd light && python3 -B -m unittest test_portable test_compact test_connectors)
(cd light/desktop && python3 -B -m unittest test_isolation test_netproxy test_desktop)
python3 -B light/desktop/test_embed.py
python3 -B light/bench/verify_ui.py
python3 -B light/bench/transfer.py
python3 -B light/bench/office.py
python3 -B light/bench/browser.py
python3 -B light/bench/http_ab.py
```

[58 testów i symulacja RFB](unit.txt) · [22 kontrole UI i CLI](smoke.json) · [12 kontroli przenoszenia](transfer.json) · [LibreOffice na hoście i odczyt dokumentów](office.json). Sprawdzenie szerokości 390 px oznacza emulowany rozmiar okna. Bez testu fizycznego telefonu. Test interfejsów STT i TTS podstawiał zdarzenia i lokalny głos. Nie badano jakości dźwięku. [Dane o usługach i stanie połączeń](../INTEGRACJE.md).
