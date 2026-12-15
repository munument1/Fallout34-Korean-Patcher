import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from verified_091213 import extract_members, merge_main, patch_plugin, load_rules
from runtime_esm_writer import HEADER, FIELD

def sub(tag, data):
    return FIELD.pack(tag, len(data)) + data

def rec(tag, fid, data):
    return HEADER.pack(tag, len(data), 0, fid, 0, 0) + data

def plugin(name=b'Original\0', edid=b'testnpc\0'):
    return (rec(b'TES4', 0, sub(b'HEdr', b'\0'*12) +
                sub(b'MAST', b'Fallout4.esm\0') + sub(b'DATA', b'\0'*8)) +
            rec(b'NPC_', 0x01000123, sub(b'EDID', edid) +
                sub(b'FULL', name) + sub(b'ZZZZ', b'\x01\xff\x00')))

def rule(data):
    return {'source_sha256':hashlib.sha256(data).hexdigest(),
            'masters':['Fallout4.esm'], 'unreviewed_candidates':0,
            'rows':[{'id':'01000123','type':'NPC_','field':'FULL','index':0,
                     'edid':'testnpc','before_sha256':hashlib.sha256(b'Original\0').hexdigest(),
                     'korean':'테스트 이름'}]}

class Update091213(unittest.TestCase):
    def test_verified_payload_manifest(self):
        data = ROOT/'data'
        manifest=json.loads((data/'canonical/manifest.json').read_text('utf8'))
        for name in ('verified-091213.json','casino-ui-091213.json','mcm-translations.json'):
            self.assertEqual(hashlib.sha256((data/name).read_bytes()).hexdigest(),
                             manifest['addon_data_sha256'][name])
        rules = load_rules(data)
        self.assertGreater(len(rules['plugins']), 10)
        self.assertTrue(rules['games']['fo3']['rows'])
        self.assertTrue(rules['games']['fnv']['rows'])

    def test_exact_plugin_and_changed_source_safety(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); original=plugin(); src=root/'source.esp';src.write_bytes(original)
            meta=rule(original);dst=root/'translated.esp'
            report=patch_plugin(src,dst,meta)
            self.assertEqual(report['translated_fields'],1)
            self.assertEqual(src.read_bytes(),original)
            self.assertIn('테스트 이름'.encode()+b'\0',dst.read_bytes())
            self.assertIn(sub(b'ZZZZ',b'\x01\xff\x00'),dst.read_bytes())
            for payload in (plugin(b'Changed\0'),plugin(edid=b'othernpc\0')):
                src.write_bytes(payload);out=root/'unmatched.esp'
                report=patch_plugin(src,out,meta)
                self.assertEqual(report['translated_fields'],0)
                self.assertFalse(out.exists())
                self.assertEqual(src.read_bytes(),payload)

    def test_main_overlay_keeps_old_hash(self):
        meta=rule(plugin())
        key=(0x01000123,'NPC_','FULL',0)
        before='0'*64;value='이전 이름'.encode()+b'\0'
        plan={key:(before,value)};ids={key[:2]:'testnpc'}
        self.assertEqual(merge_main(plan,ids,meta),1)
        self.assertEqual(plan[key][0][before],value)
        self.assertEqual(len(plan[key][0]),2)

    def test_exact_identity_migration_only_on_reference_hash(self):
        meta=rule(plugin())
        row=meta['rows'][0]
        row.update(type='REFR', edid='mapmarker', exact_source_only=True)
        key=(0x01000123,'REFR','FULL',0)
        original=(row['before_sha256'],row['korean'].encode('utf8')+b'\0')
        plan={key:original}
        ids={key[:2]:None}
        self.assertEqual(merge_main(plan,ids,meta,source_sha256='0'*64),0)
        self.assertIsNone(ids[key[:2]])
        self.assertEqual(merge_main(plan,ids,meta,source_sha256=meta['source_sha256']),1)
        self.assertEqual(ids[key[:2]],'mapmarker')
        self.assertEqual(plan[key],original)
        ids[key[:2]]=None
        plan[(key[0],key[1],'FULL',1)]=original
        with self.assertRaises(ValueError):
            merge_main(plan,ids,meta,source_sha256=meta['source_sha256'])

    def test_named_ba2_extraction_and_bad_size(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.ba2'
            wanted='Interface/Test.swf';raw=b'abc123';compressed=zlib.compress(raw)
            name=wanted.replace('/','\\').encode()
            def archive(size):
                return (struct.pack('<4sI4sIQ',b'BTDX',1,b'GNRL',1,60+len(compressed))+
                    struct.pack('<I4sIIQIII',0,b'swf\0',0,0,60,len(compressed),size,0)+
                    compressed+struct.pack('<H',len(name))+name)
            p.write_bytes(archive(len(raw)))
            self.assertEqual(extract_members(p,[wanted,'absent.txt']),{wanted:raw})
            p.write_bytes(archive(len(raw)+1))
            with self.assertRaises(ValueError):
                extract_members(p,[wanted])

if __name__=='__main__':
    unittest.main()

