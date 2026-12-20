FROM debian:trixie-slim
# Keep the instrumented web desktop as a common layer for both variants.
# No source tree, PHP, compiler, pip, npm or Python virtualenv in this layer.
RUN set -eu; \
    export DEBIAN_FRONTEND=noninteractive; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
      chromium chromium-sandbox tigervnc-standalone-server x11-xkb-utils x11-utils xkb-data \
      python3 python3-websockets fonts-dejavu-core fonts-liberation ca-certificates; \
    rm -rf /var/lib/apt/lists/*; \
    groupadd -g 10001 pagevm; \
    useradd --create-home --uid 10001 --gid 10001 pagevm; \
    chmod 700 /home/pagevm; \
    mkdir -p /app/desktop /var/lib/xkb; \
    command -v Xtigervnc; command -v xdpyinfo; command -v xkbcomp; \
    test -x /usr/lib/chromium/chromium; \
    python3 -B -c 'from websockets.asyncio.server import serve'
ARG OFFICE=0
RUN set -eu; \
    case "$OFFICE" in \
      0) : ;; \
      1) export DEBIAN_FRONTEND=noninteractive; \
         apt-get update; \
         apt-get install -y --no-install-recommends \
           libreoffice-writer libreoffice-calc libreoffice-style-colibre fonts-crosextra-carlito; \
         rm -rf /var/lib/apt/lists/*; \
         test -x /usr/lib/libreoffice/program/soffice ;; \
      *) exit 2 ;; \
    esac
# The tiny, pinned installer is the only additional file in the build context.
# Only AUTOMATION=1 fetches the model, auxiliary runtimes and Python wheels.
ARG AUTOMATION=0
COPY install_model.py /opt/install_model.py
RUN set -eu; \
    case "$AUTOMATION:$OFFICE" in \
      0:0|0:1) : ;; \
      1:1) export DEBIAN_FRONTEND=noninteractive; \
           apt-get update; \
           apt-get install -y --no-install-recommends \
             python3-uno espeak-ng tesseract-ocr tesseract-ocr-eng python3-pip; \
           rm -rf /var/lib/apt/lists/*; \
           python3 -m pip --disable-pip-version-check install --no-cache-dir --no-compile \
             --only-binary=:all: --target=/opt/auto playwright==1.62.0; \
           python3 -m pip --disable-pip-version-check install --no-cache-dir --no-compile \
             --only-binary=:all: --target=/opt/auto --no-deps vosk==0.3.45; \
           python3 -B /opt/install_model.py --target /opt/model; \
           command -v tesseract; tesseract --list-langs | grep -Fx eng; \
           espeak-ng -v pl -q "raport"; \
           PYTHONPATH=/opt/auto python3 -B -c 'import uno, ctypes; from playwright.sync_api import sync_playwright; ctypes.CDLL("/opt/auto/vosk/libvosk.so").vosk_recognizer_new_grm; assert uno.getComponentContext() is not None' ;; \
      *) echo 'AUTOMATION=1 requires OFFICE=1' >&2; exit 2 ;; \
    esac
USER 10001:10001
WORKDIR /app
RUN test -w /home/pagevm
