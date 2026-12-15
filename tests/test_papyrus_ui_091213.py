import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from papyrus_ui_091213 import FILENAME, load_papyrus_rules, parse_pex, translate_pex


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pex(strings):
    def st(b):
        return struct.pack('<H', len(b)) + b
    return (bytes.fromhex('dec057fa03090200') + bytes(8) +
            st(b'Test.psc') + st(b'user') + st(b'host') +
            struct.pack('<H', len(strings)) + b''.join(map(st, strings)) +
            b'\x00\x01\x00\x02')


class PapyrusUI(unittest.TestCase):
    def test_manifest_and_targets(self):
        data = ROOT / 'data'
        manifest = json.loads((data / 'canonical/manifest.json').read_text('utf8'))
        self.assertEqual(digest((data / FILENAME).read_bytes()), manifest['addon_data_sha256'][FILENAME])
        rules = load_papyrus_rules(data)
        self.assertEqual(len(rules), 4)
        self.assertEqual(sum(len(r['strings']) for r in rules.values()), 12)

    def test_exact_string_and_bytecode_preservation(self):
        raw = pex([b'Debug', b'Notification', b'An alert.'])
        rule = {'source_sha256': digest(raw), 'strings': [
            {'index': 2, 'before_sha256': digest(b'An alert.'), 'korean': '알림입니다.'}]}
        before = parse_pex(raw)
        new = parse_pex(translate_pex(raw, rule))
        self.assertEqual(before[0], new[0])
        self.assertEqual(before[2], new[2])
        self.assertEqual(new[1], [b'Debug', b'Notification', '알림입니다.'.encode()])
        with self.assertRaises(ValueError):
            translate_pex(raw + b'!', rule)
        rule['strings'][0]['index'] = 1
        with self.assertRaises(ValueError):
            translate_pex(raw, rule)

    def test_truncated_or_wrong_version(self):
        for raw in (b'bad', bytes(20), pex([b'a'])[:20]):
            with self.assertRaises(ValueError):
                parse_pex(raw)
