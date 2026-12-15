import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from papyrus_ui_091213 import FILENAME, load_papyrus_rules, parse_pex, translate_pex
from audit_papyrus_display import audit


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
        self.assertEqual(len(rules), 18)
        self.assertEqual(sum(len(r['strings']) for r in rules.values()), 46)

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

    def test_direct_call_audit_accounts_for_other_string_uses(self):
        strings = [b'Test', b'Quest', b'', b'Run', b'None', b'Debug',
                   b'Notification', b'An alert.', b'::temp0']
        def u16(n):
            return struct.pack('<H', n)
        def ident(i):
            return b'\x01' + u16(i)
        def literal(i):
            return b'\x02' + u16(i)
        def compiled(shared):
            prefix = parse_pex(pex(strings))[0]
            table = b''.join(u16(len(s)) + s for s in strings)
            call = (bytes([25]) + ident(5) + ident(6) + b'\x00' +
                    b'\x03' + struct.pack('<i', 1) + literal(7))
            assignment = bytes([13]) + ident(8) + literal(7)
            function = (u16(4) + u16(2) + bytes(5) + u16(0) + u16(0) +
                        u16(2 if shared else 1) + call + (assignment if shared else b''))
            obj = (u16(1) + u16(2) + bytes(5) + u16(2) +
                   u16(0) + u16(0) + u16(0) + u16(1) +
                   u16(2) + u16(1) + u16(3) + function)
            suffix = b'\x00' + u16(0) + u16(1) + u16(0) + struct.pack('<I', len(obj)) + obj
            return prefix + table + suffix
        for shared in (False, True):
            names, refs, hits = audit(compiled(shared))
            self.assertEqual(names[7], b'An alert.')
            self.assertEqual(hits[7], [('Run', 'Notification', 0)])
            self.assertEqual(refs[7], 2 if shared else 1)
