# Odtworzenie pomiarów

Rozpakuj archiwum do nowego katalogu. Z katalogu `pagevm` uruchom `php -n bin/verify.php --all` oraz `sha256sum --quiet -c SHA256SUMS` przed zapisaniem nowych wyników. Nie wykonuj pomiarów na pulpicie z własnymi otwartymi dokumentami. Użyj świeżego, wydzielonego środowiska. W czasie pomiaru nie uruchamiaj innych obciążeń. Czasy odmów rozlicz oddzielnie. Zapisz wersję systemu, Chromium, ilość RAM, typ CPU i sposób uruchomienia.

## Przeglądarka

Wymagany Linux, Python 3, Playwright dla Pythona, zainstalowany Chromium z działającą piaskownicą oraz PHP CLI. Test użyje `pdftotext`, jeśli jest dostępny. Dla binarnego Chromium poza Playwright ustaw `PAGEVM_CHROMIUM` na pełną ścieżkę. Uruchom kolejno.

```sh
python3 -B light/bench/dev4/policy.py > /tmp/policy.json
python3 -B light/bench/dev4/local_voice.py --site "$PWD/plesk" --mic --out /tmp/voice-local.json
python3 -B plesk/tests/check_integrity.py
python3 -B plesk/tests/sw_voice.py
```

Pierwszy skrypt uruchamia ONNX i testuje granice polityki z licznikiem wywołań zamiast edytora. Drugi instaluje aplikację w osobnym profilu, zamyka PHP, uruchamia ponownie Chromium offline i wykonuje realne zadania. Opcja `--mic` przekazuje przygotowany WAV do wirtualnego mikrofonu Chromium. Bez niej pomijany jest tylko ten scenariusz. Dla osobnej serii 64 próbek zobacz [opis STT](speech.md). Środowisko testowe z natywnymi zależnościami oraz wywołanie `desktop_voice.py` opisują kod i [wymagania wykonawcy](../../runner/README.md).

## Docker Compose z noVNC

Pierwsze zbudowanie wymaga sieci. Można je przeprowadzić wcześniej, a następnie zatrzymać usługę i uruchomić ponownie w tym samym wariancie. Użyj osobnego hosta testowego lub świeżego woluminu, aby uniknąć mieszania sesji.

```sh
PAGEVM_INTERNET=0 sh Tiger.sh --auto
```

1. Otwórz link otrzymany ze skryptu w Chromium. Nie zamieszczaj tego linku w raporcie. Poczekaj na załadowanie panelu **Zleć zadanie** wewnątrz zdalnego pulpitu. W razie pustej strony po uruchomieniu kiosku odśwież wewnętrzną kartę klawiszem F5.
2. Wybierz **Nadaj uprawnienia**, włącz wszystkie trzy opcje, pozostaw domyślne limity i kliknij **Włącz autonomię**. Nie modyfikuj przykładowej tabeli w trakcie testu.
3. Uruchom **ODS + PDF**. Po komunikacie **Zweryfikowano** uruchom **Suma + OCR**. Oczekuj tego samego wyniku kwotowego. Nie potwierdzaj planu. Dodatkowo możesz sprawdzić próbkę **Odmowa**. Liczba pozostałych zadań powinna zostać bez zmian po odmowie.
4. Wybierz **Dziennik sesji** i **Pobierz dziennik**. Zachowaj go w katalogu Downloads wewnętrznego Chromium. Gdy przeglądarka nadaje numer tej kopii, podaj nazwę jako argument po ostatnim znaku `-` poniższego polecenia, np. `'PageVM-sesja (1).json'`.
5. Na hoście wywołaj kontrolę archiwów i zgodności z dziennikiem. Kontrola odczytuje wyniki, nie uruchamia ponownie zadań. Następnie zatrzymaj pulpit.

```sh
PAGEVM_OFFICE=1 PAGEVM_AUTO=1 PAGEVM_INTERNET=0 docker compose -p pagevm-light -f light/desktop/compose.yaml exec -T desktop python3 -B - < light/bench/dev4/check_session.py
sh Tiger.sh stop
```

Sesja i archiwa zawierają dane zadania. Zadbaj o ich prywatność. Nie używaj uprawnień sesji głosowej do zadań, w których pomyłka rozpoznawania byłaby nieodwracalna.

Do pomiaru zasobów Local na Linuksie potrzebny jest jeszcze pakiet Pythona `psutil`. Przykład rejestruje również instalację i ponowne otwarcie przeglądarki.

```sh
python3 -B light/bench/dev4/measure.py /tmp/local-resources.json -- python3 -B light/bench/dev4/local_voice.py --mic --out /tmp/voice-local.json
```

Skrypt `python3 -B light/bench/dev4/summary.py` sprawdza pakiet dostarczonych dowodów. Własne wyniki zachowaj osobno. Przy ponownym pomiarze testu na hoście użyj `python3 -B light/bench/dev4/desktop_voice.py --out /tmp/host.json`.
