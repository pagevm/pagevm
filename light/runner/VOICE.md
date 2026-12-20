# Głos w wykonawcy PageVM

Moduł działa lokalnie na CPU. Synteza korzysta z polecenia `espeak-ng` (opcjonalnie `espeak`), a rozpoznawanie z polskiego modelu Vosk. Nie używa Web Speech API ani usług w chmurze. Przesłaniem i zatwierdzeniem polecenia zajmuje się wywołujący. Sam Vosk nie potwierdza tożsamości mówiącego.

- `speak(folder, 45000)` przyjmuje kwotę w groszach. Zapisuje nagranie z sumą w nowym pliku `folder/result.wav` i zwraca metadane. Nie nadpisuje istniejącego pliku. Kwoty obliczone przez inne aplikacje trzeba najpierw sprawdzić. Nie są odczytywane notatki ani nazwy plików.
- `recognize(plik_wav)` zwraca jeden kandydat z gramatyki „uruchom raport”, „pokaż wykres”, „otwórz arkusz” i „anuluj”. Inne wyniki, cisza, brak szczegółów o słowach i niska pewność powodują błąd `ValueError`. Nie każdy rozpoznany kandydat musi być obsługiwany przez dany plan. Wykonawca musi sprawdzać dozwolony zamiar i uprawnienia. Pomyłki i powtórki nagrań są możliwe. Nie używaj głosu jako autoryzacji działań nieodwracalnych.
- WAV wejściowy musi być mono PCM 16-bit. Obsługiwane częstotliwości wynoszą 16, 22,05, 24, 32, 44,1 i 48 kHz. Maksymalny czas to 10 s i maksymalny rozmiar to 2 MiB.
- Funkcje nie włączają fizycznego mikrofonu ani głośnika. RFB nie transportuje tu dźwięku. Plik wynikowy może zawierać dane finansowe i powinien pozostawać prywatny.

## Odtworzenie testów bez sieci

W teście linuksowym x86_64 użyto Pythona 3.13.5, polecenia eSpeak NG 1.52.0 i biblioteki Vosk 0.3.45 dla tej architektury z polskim modelem [vosk-model-small-pl-0.22](https://alphacephei.com/vosk/models). Wymagane są lokalne zależności i rozpakowany katalog modelu zawierający `am/final.mdl`. Jeśli masz pełne PageVM 0.16.0-dev.4, model znajdziesz w `voice/vendor/pl-0.22.tar.gz`, w katalogu `model/`. Model zajmuje około 91 MiB po rozpakowaniu. Wybierz lokalnie zainstalowany pakiet Pythona `vosk` albo ustaw dodatkowo `PAGEVM_VOSK_LIB` na bezwzględną ścieżkę do zaufanej biblioteki `libvosk.so`. Ten drugi wariant używa standardowego modułu ctypes. Nie przyjmuj ścieżki do biblioteki lub modelu z danych użytkownika ani z planu. W Dockerze wskaż ścieżki wewnętrzne. Do odtworzenia pełnego benchmarku wymagany jest Python 3.11+.

W katalogu `pagevm`, po przygotowaniu zależności, przykładowy wariant z biblioteką współdzieloną wygląda następująco.

```sh
export PAGEVM_VOSK_MODEL=/opt/model
export PAGEVM_VOSK_LIB=/opt/voice/libvosk.so
python3 -B light/runner/test_voice.py -v
python3 -B light/runner/test_voice.py --benchmark
```

Ostatnie polecenie zastępuje lokalną kopię [wyniku](../bench/dev2/voice.json). Po wczytaniu biblioteki silnik buforuje jeden model w procesie. Ponowne wywołanie osobnego procesu oznacza ponowne wczytanie modelu.

## Wynik testu na hoście

Sześć testów automatycznych zakończyło się pomyślnie. W benchmarku nagrano 18 rzeczywistych przebiegów PCM z syntetycznym polskim głosem przy ustawieniach tempa 130, 155 i 175. Dla każdej frazy użyto trzech temp. Poza czterema poleceniami sprawdzono „zrób zakupy” oraz „włącz radio”. Vosk poprawnie dopasował 12 z 12 wypowiedzi z gramatyki i odrzucił 6 z 6 wypowiedzi spoza gramatyki. Pierwsze rozpoznanie z ładowaniem modelu trwało 450 ms. Mediana 17 kolejnych prób wyniosła 26,81 ms. Mediana syntezy wraz ze sprawdzeniem pliku wyniosła 5,8 ms. Te czasy nie obejmują wypowiedzenia, transmisji, odtworzenia ani wykonania polecenia. Wygenerowane podsumowanie kwoty 450 zł trwało 4,177 s przy 22 050 Hz i zajęło 184 230 B.

To pomiar wąskiej gramatyki ze znanym syntetycznym mówcą i czystym sygnałem. Nie daje oszacowania skuteczności dla rozmów, hałasu, obcych głosów ani mikrofonu. Wersję kontenerową i przebieg po noVNC należy oceniać oddzielnie.
