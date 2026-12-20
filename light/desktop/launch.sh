#!/bin/sh
# Local PageVM Light desktop. Run via sh from any working directory.
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
usage() {
  cat <<'HELP'
PageVM Light · desktop
  sh light/desktop/launch.sh                   Start Chromium w noVNC
  sh Tiger.sh --demo                           Test głos → PTY → GUI → OCR → UNO → WAV
  sh Tiger.sh --auto                           Włącz wykonawcę w pulpicie
  sh Tiger.sh zadanie                          Powtórz zadanie w aktywnej sesji --auto
  sh light/desktop/launch.sh --office          Chromium i LibreOffice Writer oraz Calc
  sh light/desktop/launch.sh --no-browser      Start i wypisanie prywatnego adresu
  sh light/desktop/launch.sh --build           Odśwież bazę i przebuduj po zatrzymaniu
  sh light/desktop/launch.sh status            Stan usług
  sh light/desktop/launch.sh link              Prywatny adres sesji
  sh light/desktop/launch.sh logs              Ostatnie komunikaty
  sh light/desktop/launch.sh sprawdz           Diagnostyka izolacji Chromium
  sh light/desktop/launch.sh oba               Wymaga otwartej drugiej przeglądarki
  sh light/desktop/launch.sh siec              Kontrola HTTPS z kontenera
  sh light/desktop/launch.sh wgraj PLIK        Wyślij do Wejscie
  sh light/desktop/launch.sh odbierz           Pobierz pliki z Downloads do out/
  sh light/desktop/launch.sh benchmark browser Pomiar cgroup v2 przez około 12 s
  sh light/desktop/launch.sh stop              Zakończ, zachowując pliki i profile
  sh Tiger.sh zadanie PLIK.csv [report|audit|documents|total]
Do --office, --auto lub --demo można dodać --build lub --no-browser.
PAGEVM_OFFICE=0|1, PAGEVM_INTERNET=0|1, PAGEVM_PORT=6083
HELP
}
action=start
auto=${PAGEVM_AUTO:-0}
demo=0
input=''
open_browser=yes
build=no
office=${PAGEVM_OFFICE:-0}
net=${PAGEVM_INTERNET:-1}
port=${PAGEVM_PORT:-6083}
case "${1:-}" in
  help|-h|--help) usage; exit 0 ;;
  zadanie)
    action=zadanie
    [ "$#" -le 3 ] || fail 'zadanie [PLIK.csv [report|audit|documents|total]]'
    flow=report
    if [ "$#" -ge 2 ]; then
      case "$2" in /*) input=$2 ;; *) input=$PWD/$2 ;; esac
      [ -f "$input" ] && [ ! -L "$input" ] || fail 'Wskaż zwykły plik CSV.'
      if [ "$#" = 3 ]; then flow=$3; fi
      case "$flow" in report|audit|documents|total) : ;; *) fail 'Błędny wariant.' ;; esac
    fi ;;
  status|link|logs|sprawdz|oba|siec|odbierz|stop)
    action=$1
    [ "$#" -eq 1 ] || fail 'Nieoczekiwany argument.' ;;
  benchmark)
    action=benchmark
    [ "$#" -le 2 ] || fail 'Podaj jedną nazwę etapu.'
    stage=${2:-work}
    case "$stage" in home|writer|calc|browser|restore|work) ;; *) fail 'Wybierz home, writer, calc, browser, restore lub work.' ;; esac ;;
  wgraj)
    action=wgraj
    [ "$#" -eq 2 ] || fail 'Wskaż jeden zwykły plik.'
    case "$2" in /*) src=$2 ;; *) src=$PWD/$2 ;; esac
    [ -f "$src" ] && [ ! -L "$src" ] || fail 'Wybierz zwykły plik.'
    name=${src##*/}
    case "$name" in .*|*:*|*[![:alnum:]._\ -]*) fail 'Użyj prostej nazwy bez znaków specjalnych.' ;; esac ;;
  *)
    for option in "$@"; do
      case "$option" in
        --demo) auto=1; office=1; demo=1 ;;
        --auto) auto=1; office=1 ;;
        --office) office=1 ;;
        --no-browser) open_browser=no ;;
        --build) build=yes ;;
        start) : ;;
        *) usage >&2; exit 2 ;;
      esac
    done ;;
esac
case "$auto" in 1) office=1 ;; 0) : ;; *) fail "PAGEVM_AUTO=0 lub 1" ;; esac
export PAGEVM_AUTO="$auto"
case "$office:$net" in [01]:[01]) ;; *) fail 'Ustaw PAGEVM_OFFICE i PAGEVM_INTERNET na 0 lub 1.' ;; esac
case "$port" in 0*|*[!0-9]*) fail 'Błędny port.' ;; esac
[ "$port" -ge 1024 ] && [ "$port" -le 65535 ] || fail 'Wybierz port 1024–65535.'
export PAGEVM_PORT="$port" PAGEVM_OFFICE="$office" PAGEVM_INTERNET="$net"
cd "$(dirname "$0")/../.."
[ -f light/server.py ] && [ -f desktop/bridge.py ] && [ -f desktop/vendor/novnc/core/rfb.js ] || fail 'Rozpakuj cały katalog pagevm.'
command -v docker >/dev/null 2>&1 || fail 'Wymagany Docker z Compose v2.'
docker compose version >/dev/null 2>&1 || fail 'Brak docker compose v2.'
docker info >/dev/null 2>&1 || fail 'Uruchom Docker i sprawdź dostęp do silnika.'
compose() { docker compose -p pagevm-light -f light/desktop/compose.yaml "$@"; }
desk() { compose exec -T desktop python3 -B "$@"; }
print_link() {
  key=$(compose exec -T desktop cat /tmp/session.key) || fail 'Brak działającej sesji.'
  case "$key" in *[!0-9a-f]*) fail 'Niepoprawny klucz sesji.' ;; esac
  [ "${#key}" = 48 ] || fail 'Niepoprawny klucz sesji.'
  addr=$(compose port gateway 6083)
  [ "$addr" = "127.0.0.1:$port" ] || fail 'Port aktywnej sesji jest inny. Podaj właściwy PAGEVM_PORT.'
  url="http://$addr/#$key"
  printf '%s\n' "$url"
}
umask 077
job() {
  dest="out/zadanie-$(date +%Y%m%d-%H%M%S)-$$"
  mkdir -p out && mkdir "$dest"
  if [ -n "${input:-}" ]; then
    set -- --csv - --workflow "$flow"
  else
    set -- --voice-demo
    input=/dev/null
  fi
  if desk /app/light/runner/executor.py --desktop --stream-zip "$@" < "$input" > "$dest/raport.tmp" && [ -s "$dest/raport.tmp" ]; then
    mv "$dest/raport.tmp" "$dest/raport.zip"
    echo "Wynik zadania w $PWD/$dest/raport.zip"
  else
    rm -f "$dest/raport.tmp"
    rmdir "$dest" || :
    fail 'Wykonawca przerwał zadanie. Sprawdź log i aktywny profil --auto.'
  fi
}
case "$action" in
  zadanie) job; exit ;;
  stop) compose down --timeout 45; exit ;;
  status) compose ps --all; exit ;;
  sprawdz) desk /app/light/desktop/isolation.py; exit ;;
  oba) desk /app/light/desktop/isolation.py --both; exit ;;
  siec) desk /app/light/desktop/check_https.py; exit ;;
  logs) compose logs --tail 60; exit ;;
  link) print_link; exit ;;
  odbierz)
    dir="out/pobrane-$(date +%Y%m%d-%H%M%S)-$$"
    mkdir -p out && mkdir "$dir"
    if desk /app/light/desktop/downloads.py >"$dir/pliki.tmp"; then
      mv "$dir/pliki.tmp" "$dir/pliki.zip"
    else
      rm -f "$dir/pliki.tmp"; rmdir "$dir" || :
      fail 'Nie zapisano plików. Sprawdź Downloads i miejsce na dysku.'
    fi
    printf 'Pliki są w %s/%s/pliki.zip\n' "$PWD" "$dir"; exit ;;
  wgraj)
    desk -c 'import sys,shutil;from pathlib import Path
p=Path("/home/pagevm/Wejscie") / sys.argv[1]
with p.open("xb") as f: shutil.copyfileobj(sys.stdin.buffer, f)' "$name" < "$src"
    printf 'W oknie wyboru pliku wskaż /home/pagevm/Wejscie/%s\n' "$name"; exit ;;
  benchmark)
    dir="out/pomiar-$stage-$(date +%Y%m%d-%H%M%S)-$$"
    mkdir -p out && mkdir "$dir"
    echo 'Obserwacja przez 12 sekund. Pozostaw badany widok otwarty.'
    compose exec -T gateway python3 -B /load.py "$stage" </dev/null >"$dir/gateway.json" &
    probe=$!
    desk /app/light/desktop/load.py "$stage" </dev/null >"$dir/desktop.json"
    wait "$probe"
    cat "$dir/desktop.json" "$dir/gateway.json" | desk /app/light/desktop/load.py sum >"$dir/result.json"
    printf 'Wynik w %s/result.json\n' "$dir"; exit ;;
esac
compose config -q
running=$(compose ps -q desktop)
if [ -n "$running" ]; then
  [ "$build" = no ] || fail 'Zapisz pracę i najpierw użyj stop.'
  active=$(docker inspect -f '{{.Config.Image}}' "$running")
  [ "$active" = "pagevm-light:0.17.0-dev.4-$office-$auto" ] || fail 'Inny wariant. Zapisz pracę i użyj stop przed zmianą trybu.'
  active_net=$(compose exec -T gateway python3 -B -c 'import os;print(os.environ["PAGEVM_INTERNET"])')
  [ "$active_net" = "$net" ] || fail 'Zapisz pracę i użyj stop przed zmianą trybu sieci.'
  [ "$(compose port gateway 6083)" = "127.0.0.1:$port" ] || fail 'Sprawdź port aktywnej sesji.'
else
  [ -z "$(compose ps -aq)" ] || fail 'Sesja zatrzymana częściowo. Uruchom polecenie stop i ponów start.'
  if [ "$build" = yes ]; then
    compose build --pull --no-cache desktop
  elif ! docker image inspect "pagevm-light:0.17.0-dev.4-$office-$auto" >/dev/null 2>&1; then
    compose build desktop
  fi
fi
compose up -d --no-build --pull never --no-recreate --wait --wait-timeout 480 ||
  fail 'Brak gotowości. Sprawdź logs i port.'
echo 'Zachowaj pełny adres dla siebie. Umożliwia sterowanie sesją.'
print_link
if [ "$open_browser" = yes ]; then
  if command -v open >/dev/null 2>&1 && [ "$(uname -s)" = Darwin ]; then
    open "$url" >/dev/null 2>&1 || :
  elif command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    xdg-open "$url" >/dev/null 2>&1 &
  fi
fi

if [ "$demo" = 1 ]; then
  job
fi
