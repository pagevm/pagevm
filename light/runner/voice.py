"""Polish VUI. Local speech only. This module never executes recognized text."""
from array import array
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import wave

COMMANDS = ('uruchom raport', 'pokaż wykres', 'otwórz arkusz', 'anuluj')
MAX_WAV_BYTES = 2 * 1024 * 1024


def _samples(wav: Path, limit_seconds: int):
    # Reject pipes, symlinks, unexpectedly large files and malformed RIFF data.
    attrs = wav.lstat()
    if not stat.S_ISREG(attrs.st_mode) or not 44 < attrs.st_size <= MAX_WAV_BYTES:
        raise ValueError('Wybierz zwykły plik WAV do 2 MiB.')
    fd = os.open(wav, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) |
                 getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as f:
        if not os.path.samestat(attrs, os.fstat(f.fileno())):
            raise ValueError('Plik WAV zmienił się podczas otwierania.')
        data = f.read(MAX_WAV_BYTES+1)
    if len(data) != attrs.st_size:
        raise ValueError('Niespójny rozmiar WAV.')
    try:
        with wave.open(io.BytesIO(data), 'rb') as f:
            hz, frames = f.getframerate(), f.getnframes()
            if (f.getnchannels() != 1 or f.getsampwidth() != 2 or f.getcomptype() != 'NONE'
                or hz not in (16000, 22050, 24000, 32000, 44100, 48000)
                or not hz//5 <= frames <= hz*limit_seconds):
                raise ValueError('Potrzebny WAV mono PCM 16 bit, 16–48 kHz, do %d s.' % limit_seconds)
            raw = f.readframes(frames)
    except (wave.Error, EOFError) as exc:
        raise ValueError('Uszkodzony plik WAV.') from exc
    if len(raw) != frames*2:
        raise ValueError('Niekompletny strumień WAV.')
    pcm = array('h', raw)
    if sys.byteorder != 'little':
        pcm.byteswap()
    peak = max(abs(min(pcm)), abs(max(pcm)))
    if peak < 160:
        raise ValueError('Brak sygnału dźwiękowego.')
    return raw, dict(sample_rate=hz, frames=frames, seconds=round(frames/hz, 3),
                     peak=peak, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def _unit(n, forms):
    return forms[0] if n == 1 else forms[1] if n%10 in (2,3,4) and n%100 not in (12,13,14) else forms[2]


def _synthesize(out: Path, text: str, speed=150):
    executable = shutil.which('espeak-ng') or shutil.which('espeak')
    if not executable:
        raise RuntimeError('Brak espeak-ng w PATH.')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'voice.wav'
        try:
            subprocess.run([executable, '-v', 'pl', '-s', str(speed), '-w', str(path), text],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           check=True, timeout=30)
        except subprocess.SubprocessError as exc:
            raise RuntimeError('Nie udało się wygenerować mowy.') from exc
        meta = _samples(path, 40)[1]
        with out.open('xb') as f:
            f.write(path.read_bytes())
    return dict(engine=Path(executable).name, lang='pl', file=out.name, **meta)


def speak(out: Path, total: int) -> dict:
    """Generate an offline WAV with the total in grosze. No filenames or notes are spoken."""
    if type(total) is not int or not 0 <= total < 20_000_000_000_000:
        raise ValueError('Niepoprawna kwota w groszach.')
    zl, gr = divmod(total, 100)
    z = _unit(zl, ('złoty','złote','złotych'))
    g = _unit(gr, ('grosz','grosze','groszy'))
    text = f'Suma wydatków wynosi {zl} {z}' + (f' i {gr} {g}.' if gr else '.')
    return _synthesize(Path(out)/'result.wav', text)


class _Native:
    """Vosk 0.3.45 C API, optional direct link from a trusted absolute path."""
    def __init__(self, path, folder):
        from ctypes import CDLL, c_int as I, c_char_p as S, c_void_p as P, c_float as F
        if not Path(path).is_absolute() or not Path(path).is_file():
            raise ValueError('Wskaż pełną ścieżkę do zaufanej biblioteki Vosk.')
        self.lib = CDLL(path)
        for symbol, ret, args in (
            ('set_log_level', None, [I]), ('model_new', P, [S]), ('model_free', None, [P]),
            ('recognizer_new_grm', P, [P,F,S]), ('recognizer_set_words', None, [P,I]),
            ('recognizer_accept_waveform', I, [P,S,I]), ('recognizer_result', S, [P]),
            ('recognizer_final_result', S, [P]), ('recognizer_free', None, [P])
        ):
            f = getattr(self.lib, 'vosk_'+symbol)
            f.restype, f.argtypes = ret, args
        self.lib.vosk_set_log_level(-1)
        self.model = self.lib.vosk_model_new(os.fsencode(folder))
        if not self.model:
            raise RuntimeError('Błąd odczytu modelu Vosk.')

    def __del__(self):
        if getattr(self,'model',None):
            self.lib.vosk_model_free(self.model)

    def decode(self, raw, rate, grammar):
        lib = self.lib
        ptr = lib.vosk_recognizer_new_grm(self.model, rate, grammar.encode('utf-8'))
        if not ptr:
            raise RuntimeError('Vosk nie wczytał gramatyki.')
        parts = []
        try:
            lib.vosk_recognizer_set_words(ptr,1)
            for pos in range(0,len(raw),4000):
                buf = raw[pos:pos+4000]
                res = lib.vosk_recognizer_accept_waveform(ptr, buf, len(buf))
                if res < 0:
                    raise RuntimeError('Błąd dekodowania WAV.')
                if res:
                    parts.append(json.loads(lib.vosk_recognizer_result(ptr)))
            parts.append(json.loads(lib.vosk_recognizer_final_result(ptr)))
            return parts
        finally:
            lib.vosk_recognizer_free(ptr)


@lru_cache(maxsize=1)
def _load_model(folder: str, library: str):
    if library:
        return _Native(library,folder), None
    try:
        import vosk
    except ImportError as exc:
        raise RuntimeError('Brak opcjonalnego modułu vosk.') from exc
    vosk.SetLogLevel(-1)
    return vosk.Model(folder), vosk.KaldiRecognizer


def recognize(wav: Path) -> str:
    """Return one candidate from a small Polish grammar. Does not authorize an action."""
    raw, meta = _samples(Path(wav), 10)
    path = os.environ.get('PAGEVM_VOSK_MODEL')
    if not path or not (Path(path)/'am/final.mdl').is_file():
        raise RuntimeError('Wskaż rozpakowany lokalny model PL przez PAGEVM_VOSK_MODEL.')
    model, decoder = _load_model(str(Path(path).resolve()), os.environ.get('PAGEVM_VOSK_LIB',''))
    grammar = json.dumps([*COMMANDS, '[unk]'], ensure_ascii=False)
    if decoder is None:
        parts = model.decode(raw, meta['sample_rate'], grammar)
    else:
        rec = decoder(model, meta['sample_rate'], grammar)
        rec.SetWords(True)
        parts = []
        for pos in range(0,len(raw),4000):
            if rec.AcceptWaveform(raw[pos:pos+4000]):
                parts.append(json.loads(rec.Result()))
        parts.append(json.loads(rec.FinalResult()))
    text = ' '.join(x['text'] for x in parts if x.get('text')).strip()
    words = [w for p in parts for w in p.get('result', [])]
    if (text not in COMMANDS or not words or any(w.get('conf', 0) < .80 for w in words)
        or ' '.join(w.get('word','') for w in words) != text):
        raise ValueError('Nie rozpoznano jednoznacznego polecenia.')
    return text
