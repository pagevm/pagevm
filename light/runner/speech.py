"""Recognize one closed Polish phrase on a desktop. Never execute it here."""
import json
import os
import struct
import threading
import time
from functools import lru_cache
from pathlib import Path
from .voice import _load_model

MAX_BYTES = 640044
MODEL_LOCK = threading.Lock()
GRAMMAR = Path(__file__).resolve().parents[2] / 'local/grammar.json'


@lru_cache(maxsize=1)
def _grammar():
    return json.loads(GRAMMAR.read_text('utf-8'))


def command(transcript: str) -> str:
    if type(transcript) is not str or transcript not in _grammar()['phrases']:
        raise ValueError('Nie rozpoznano pełnej dozwolonej frazy.')
    return _grammar()['phrases'][transcript]


def expected_dsl(transcript: str) -> list[str]:
    command(transcript)
    return list(_grammar()['dsl'][transcript])


def _read(wav):
    if type(wav) is not bytes or not 9644 <= len(wav) <= MAX_BYTES or len(wav) % 2:
        raise ValueError('Wymagany WAV PCM16 mono 16 kHz od 0,3 do 20 s.')
    expected = struct.pack('<4sI8sIHHIIHH4sI', b'RIFF', len(wav)-8, b'WAVEfmt ',
                           16, 1, 1, 16000, 32000, 2, 16, b'data', len(wav)-44)
    if wav[:44] != expected:
        raise ValueError('Nieprawidłowy nagłówek WAV.')
    raw = wav[44:]
    if not any(abs(v[0]) >= 160 for v in struct.iter_unpack('<h',raw)):
        raise ValueError('Brak sygnału dźwiękowego.')
    return raw


def _decode(raw):
    path = os.environ.get('PAGEVM_VOSK_MODEL')
    if not path or not (Path(path)/'am/final.mdl').is_file():
        raise RuntimeError('Brak lokalnego modelu PL.')
    model, decoder = _load_model(str(Path(path).resolve()), os.environ.get('PAGEVM_VOSK_LIB',''))
    spec = _grammar()
    vocab = json.dumps([*spec['phrases'], *spec['reject'], '[unk]'],ensure_ascii=False)
    stream = bytes(8000)+raw+bytes(6400)
    if decoder is None:
        return model.decode(stream,16000,vocab)
    rec = decoder(model,16000,vocab)
    rec.SetWords(True)
    parts = []
    for pos in range(0,len(stream),4000):
        if rec.AcceptWaveform(stream[pos:pos+4000]):
            parts.append(json.loads(rec.Result()))
    parts.append(json.loads(rec.FinalResult()))
    return parts


def _check_gaps(raw, words):
    # A recognizer can discard a short word (including a negation) with high
    # confidence on each remaining word. Fail closed on unmatched voiced gaps.
    from array import array
    import sys
    signal = array('h', bytes(8000)+raw+bytes(6400))
    if sys.byteorder != 'little':
        signal.byteswap()
    threshold = max(abs(min(signal)),abs(max(signal)))**2 * 160 / 1600
    prev = 0
    for word in words + [{'start':len(signal)/16000,'end':len(signal)/16000}]:
        start,end = (int(word[field]*16000) for field in ('start','end'))
        if not 0 <= start <= end <= len(signal):
            raise ValueError('Niepewne znaczniki czasu mowy.')
        count = 0
        for i in range(prev,start-159,160):
            if sum(v*v for v in signal[i:i+160]) > threshold:
                count += 1
                if count >= 8:
                    raise ValueError('Nierozpoznany fragment nagrania. Powtórz całą frazę.')
        prev = end


def recognize(wav: bytes) -> dict:
    start = time.monotonic()
    raw = _read(wav)
    if not MODEL_LOCK.acquire(False):
        raise RuntimeError('Dekoder zajęty.')
    try:
        parts = _decode(raw)
        if os.environ.get('PAGEVM_AUTO')=='1':
            _load_model.cache_clear()
    finally:
        MODEL_LOCK.release()
    text = ' '.join(x['text'] for x in parts if x.get('text')).strip()
    words = [w for p in parts for w in p.get('result', [])]
    if (not words or ' '.join(w.get('word','') for w in words) != text or
            not all(0.85 <= w.get('conf',0) <= 1 for w in words)):
        raise ValueError('Niepewne rozpoznanie mowy.')
    _check_gaps(raw,words)
    return dict(transcript=text,command=command(text),dsl=expected_dsl(text),
                backend='vosk-native-pl',ms=round(1000*(time.monotonic()-start),2),
                minConfidence=min(w['conf'] for w in words))
