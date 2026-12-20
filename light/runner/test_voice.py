"""Offline WAV roundtrip. python3 -B light/runner/test_voice.py [--benchmark]."""
from pathlib import Path
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
import wave

if __package__:
    from . import voice
else:
    import voice


def make_audio(dest, content):
    with wave.open(str(dest),'wb') as w:
        w.setparams((1,2,16000,0,'NONE','not compressed'))
        w.writeframes(content)


class VoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)

    def test_limit_negative_or_command_text(self):
        for v in (False,-1,0.5,20_000_000_000_000,'uruchom raport'):
            with self.assertRaises(ValueError):
                voice.speak(self.out,v)

    def test_silence_rejected_before_decoder(self):
        p = self.out/'zero.wav'
        make_audio(p,bytes(32000))
        with self.assertRaises(ValueError):
            voice.recognize(p)

    def test_too_long(self):
        p = self.out/'long.wav'
        make_audio(p,b'AB'*180000)
        with self.assertRaises(ValueError):
            voice.recognize(p)

    def test_damaged_wav(self):
        p = self.out/'bad.wav'
        make_audio(p,b'AB'*16000)
        p.write_bytes(p.read_bytes()[:-1000])
        with self.assertRaises(ValueError):
            voice.recognize(p)

    @unittest.skipUnless(shutil.which('espeak-ng') or shutil.which('espeak'), 'No local synthesizer')
    def test_real_wav_no_overwrite(self):
        record = voice.speak(self.out, 45000)
        self.assertGreater(record['peak'],100)
        self.assertTrue((self.out/'result.wav').is_file())
        with self.assertRaises(FileExistsError):
            voice.speak(self.out, 45000)

    @unittest.skipUnless(os.getenv('PAGEVM_VOSK_MODEL') and shutil.which('espeak-ng'), 'Missing offline engine')
    def test_real_asr(self):
        p = self.out/'start.wav'
        voice._synthesize(p, 'uruchom raport')
        self.assertEqual(voice.recognize(p),'uruchom raport')


def bench():
    engine = shutil.which('espeak-ng') or shutil.which('espeak')
    version = subprocess.check_output([engine,'--version'],text=True,timeout=10).split('  Data at:')[0].strip()
    lib = os.getenv('PAGEVM_VOSK_LIB')
    output = dict(python=platform.python_version(), os=platform.system(), arch=platform.machine(),
                  tts=version, stt='Vosk '+('C API' if lib else 'Python'),
                  model=Path(os.environ['PAGEVM_VOSK_MODEL']).name, microphone=False,
                  scope='Synthetic Polish speech only. Restricted grammar. First decode includes model load. One sample per phrase and rate.',
                  commands=list(voice.COMMANDS), samples=[])
    if lib:
        with open(lib,'rb') as f:
            output['libvosk_sha256']=voice.hashlib.file_digest(f,'sha256').hexdigest()
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        output['result']=voice.speak(folder,45000)
        for pos,text in enumerate((*voice.COMMANDS,'zrób zakupy','włącz radio')):
            for speed in [130,155,175]:
                p = folder/f'{pos}-{speed}.wav'
                start=time.monotonic()
                meta=voice._synthesize(p,text,speed)
                mid=time.monotonic()
                expected=text if text in voice.COMMANDS else ''
                try:
                    actual=voice.recognize(p)
                except ValueError:
                    actual=''
                end=time.monotonic()
                output['samples'].append(dict(phrase=text,speed=speed,expected=expected,recognized=actual,
                   tts_ms=round((mid-start)*1000,2), stt_ms=round((end-mid)*1000,2),
                   duration_s=meta['seconds'],sha256=meta['sha256'],match=expected==actual))
                p.unlink()
    rows=output['samples']
    output.update(positive=sum(bool(s['expected']) and s['match'] for s in rows),
                  rejected=sum(not s['expected'] and s['match'] for s in rows),
                  n=len(rows), stt_first_ms=rows[0]['stt_ms'],
                  stt_warm_median_ms=statistics.median(s['stt_ms'] for s in rows[1:]),
                  tts_median_ms=round(statistics.median(s['tts_ms'] for s in rows),2))
    where=Path(__file__).resolve().parents[1]/'bench/dev2/voice.json'
    where.parent.mkdir(exist_ok=True,parents=True)
    where.write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print({k:v for k,v in output.items() if k!='samples'})
    return int(any(not row['match'] for row in rows))


if __name__=='__main__':
    if sys.argv[1:]==['--benchmark']:
        raise SystemExit(bench())
    unittest.main()
