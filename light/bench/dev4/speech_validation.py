"""Validation boundary tests. No model or sound device required."""
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'light'))
from runner import speech


def pcm(length,value=1000):
    return struct.pack('<4sI8sIHHIIHH4sI', b'RIFF', length*2+36, b'WAVEfmt ',
                       16, 1, 1, 16000, 32000, 2, 16, b'data', length*2)+struct.pack('<h',value)*length


class Bounds(unittest.TestCase):
    def test_endpoints(self):
        for size in (4800,320000):
            self.assertEqual(len(speech._read(pcm(size))),2*size)

    def test_malformed(self):
        for body in (None, '', b'', pcm(4799), pcm(320001), pcm(4800,0), pcm(6200)[:-2], pcm(4800)+b'x'):
            with self.subTest(length=len(body or [])),self.assertRaises(ValueError):
                speech.recognize(body)

    def test_inconsistent_header(self):
        for i in range(44):
            data=bytearray(pcm(4800))
            data[i]^=1
            with self.subTest(index=i),self.assertRaises(ValueError):
                speech.recognize(bytes(data))

    def test_exact(self):
        spec=json.loads((ROOT/'local/grammar.json').read_text('utf-8'))
        for s,nl in spec['phrases'].items():
            self.assertEqual(speech.command(s),nl)
            self.assertEqual(speech.expected_dsl(s),spec['dsl'][s])
            for bad in [None, [], '', s[:-1], 'nie '+s, s+' anuluj', s+' [unk]', s.lower()+'\n']:
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    speech.expected_dsl(bad)

    def test_gap(self):
        body=pcm(16000)[44:]
        speech._check_gaps(body,[dict(start=.25,end=1.25)])
        for spans in [[(.40,1.25)],[(.25,.85),(.95,1.25)],[(.25,1.10)]]:
            with self.subTest(spans=spans),self.assertRaises(ValueError):
                speech._check_gaps(body,[dict(start=a,end=b) for a,b in spans])


if __name__=='__main__':unittest.main(verbosity=2)
