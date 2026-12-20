# Chromium i filtr seccomp

Filtr kontenera i sandbox przeglądarki to dwie różne warstwy. W kontenerze pulpitu Chromium powinien działać bez roota z włączonym mechanizmem przestrzeni nazw użytkownika oraz filtrami seccomp-BPF dla procesów renderujących. Dodatkowy profil kontenera daje mu uprawnienie do wywołania funkcji tworzących te przestrzenie. Nadal obowiązują kontrole jądra, AppArmor i SELinux.

## Zakres zmian

Plik `seccomp-chromium.json` powstał przez modyfikację [profilu Moby](https://github.com/moby/profiles/blob/8c7b0d245fcc96dcb12ded02e1c2a976933cda90/seccomp/default.json) na [licencji Apache 2.0](LICENSE-moby-profiles.txt). Profil dotyczy usługi pulpitu z `cap_drop: [ALL]` i `no-new-privileges:true`. Pozostałe kontenery powinny zachować standardowe ograniczenia Dockera. Względem przypiętego pliku PageVM usuwa uprawnienia zależne od dodatkowych capabilities i dodaje następujące wyjątki na amd64 i arm64.

| Wywołanie | Zakres wyjątków |
|---|---|
| `clone` | Dodatkowe kombinacje bitów przestrzeni nazw USER, PID, USER + PID oraz USER + PID + NET. Pozostałe bity przestrzeni nazw z maski Moby muszą być wyzerowane. |
| `unshare` | Dokładnie `CLONE_NEWUSER`. |
| `chroot` | Chromium może ograniczyć dostęp do systemu plików w nowej przestrzeni użytkownika. Sam filtr nie nadaje kontenerowi capability do wykonywania chroot. |

Profil nie przyznaje dostępu do `mount`, `setns` ani `bpf`. Reguła `clone3` zwraca ENOSYS zgodnie z zachowaniem Moby dla kontenera bez dodatkowych capabilities. Wyjątki dotyczą wszystkich procesów kontenera pulpitu. W szczególności nie należy traktować ich jako izolacji dokumentów od danych innych aplikacji działających z tym samym UID.

## Weryfikacja

Otwórz `chrome://sandbox` w drugiej przeglądarce. Sprawdź mechanizm namespace i Seccomp-BPF. W tym trybie wyłączony mechanizm SUID sam w sobie nie oznacza braku ochrony. Sprawdzenie tylko wartości `Seccomp: 2` procesu głównego jest niewystarczające, bo proces dziedziczy już filtr Dockera. Porównaj liczbę filtrów procesu renderującego z procesem głównym i sprawdź zagnieżdżenie PID.

Jeżeli Chromium zgłasza brak działającego mechanizmu izolacji, sprawdź dziennik `sh light/desktop/launch.sh logs`. Zweryfikuj dostępność unprivileged user namespaces, liczbę dostępnych przestrzeni nazw i komunikaty lokalnych mechanizmów bezpieczeństwa. Odpowiednie środowisko musi je obsługiwać także wewnątrz kontenera. Nie wyłączaj zabezpieczeń hosta, nie przechodź na uprzywilejowany kontener i nie uruchamiaj przeglądarki z wyłączonym sandboxem. W razie ograniczeń hosta wybierz osobną maszynę linuksową z odpowiednią polityką.

## Odtworzenie pliku JSON

Uruchom w katalogu `pagevm`. Weryfikacja wymaga Pythona 3.9 lub nowszego, jest opcjonalna i nie jest częścią startu środowiska.

```sh
python3 -B light/desktop/make_seccomp.py --check
```

Skrypt pobiera wyłącznie powyższą wersję z repozytorium Moby i sprawdza sumę SHA-256 źródła. Można wskazać wcześniej pobrany plik flagą `--source /ścieżka/default.json`. Uruchomienie bez `--check` zapisuje wygenerowany profil. Wraz ze zmianami wersji Chromium, silnika Docker i jądra ponownie skontroluj listę wyjątków.

## Materiały źródłowe

- [Docker Engine i profile seccomp](https://docs.docker.com/engine/security/seccomp/)
- [Zasady izolacji Chromium na Linuksie](https://chromium.googlesource.com/chromium/src/+/HEAD/sandbox/linux/README.md)
- [Tworzenie przestrzeni nazw w Chromium](https://github.com/chromium/chromium/blob/main/sandbox/linux/services/namespace_sandbox.cc)
- [Chromium i izolacja systemu plików](https://github.com/chromium/chromium/blob/main/sandbox/linux/services/credentials.cc)
- [Playwright o Chromium w Dockerze](https://playwright.dev/docs/docker)
