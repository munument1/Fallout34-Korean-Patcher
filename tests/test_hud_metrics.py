import hashlib
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from preserve_fo4_hud_digits import read_swf
from restore_fo4_hud_metrics import (ASCII, HANGUL, FACES, Bits, Writer, face,
    fingerprint, label_width, read_rect, scale_shape, write_rect)


class HudMetricsTests(unittest.TestCase):
    def test_rads_label_fits_original_hud_width(self):
        assets = ROOT / 'assets/fo4_korean'
        lines = (assets / 'Interface/Translate_en.txt').read_text('utf-16').splitlines()
        labels = [line.split('\t', 1)[1] for line in lines if line.startswith('$RADS\t')]
        self.assertEqual(labels, ['RADS'])
        report = json.loads((ROOT / 'docs/FONT_REBUILD_REPORT.json').read_text('utf-8'))
        metrics = report['files']['Interface/fonts_en.swf']['hud_metrics_restoration']['faces']
        _, tags = read_swf(assets / 'Interface/fonts_en.swf')
        for fid in FACES:
            font = face(tags, fid)
            self.assertEqual(label_width(font, labels[0]),
                             metrics[str(fid)]['label_advances']['RADS']['original'])

    def test_signed_rect(self):
        for values in [(-13, 1000, -400, 15), (0, 0, 0, 0), (-50, 55, -30, 80)]:
            self.assertEqual(read_rect(write_rect(values)), values)

    def test_horizontal_straight_and_curved_shape_scaling(self):
        # Glyph with MoveTo, general straight edge, quadratic edge, EndShape.
        w = Writer()
        w.put(4, 1)
        w.put(4, 0)
        w.put(1, 0)
        w.put(5, 1)
        w.put(5, 8)
        w.signed(8, 10)
        w.signed(8, -20)
        w.put(1, 1)
        w.put(1, 1)
        w.put(4, 6)
        w.put(1, 1)
        w.signed(8, 40)
        w.signed(8, 30)
        w.put(1, 1)
        w.put(1, 0)
        w.put(4, 6)
        for v in (20, -10, -30, 40):
            w.signed(8, v)
        w.put(1, 0)
        w.put(5, 0)
        glyph = w.data()
        scaled = scale_shape(glyph, Fraction(1, 2))
        r = Bits(scaled)
        self.assertEqual((r.get(4), r.get(4)), (1, 0))
        self.assertEqual((r.get(1), r.get(5)), (0, 1))
        n = r.get(5)
        self.assertEqual((r.get(n, True), r.get(n, True)), (5, -20))
        self.assertEqual((r.get(1), r.get(1)), (1, 1))
        n = r.get(4) + 2
        self.assertEqual(r.get(1), 1)
        self.assertEqual((r.get(n, True), r.get(n, True)), (20, 30))
        self.assertEqual((r.get(1), r.get(1)), (1, 0))
        n = r.get(4) + 2
        self.assertEqual(tuple(r.get(n, True) for _ in range(4)), (10, -10, -15, 40))
        self.assertEqual((r.get(1), r.get(5)), (0, 0))

    def test_bundle_matches_verified_report(self):
        rel = 'Interface/fonts_en.swf'
        swf = ROOT / 'assets/fo4_korean' / rel
        report = json.loads((ROOT / 'docs/FONT_REBUILD_REPORT.json').read_text('utf-8'))['files'][rel]
        index = json.loads((ROOT / 'assets/fo4_korean_sources.json').read_text('utf-8'))
        self.assertEqual(hashlib.sha256(swf.read_bytes()).hexdigest(), report['result_sha256'])
        self.assertEqual(report['result_sha256'], index['files'][rel])
        _, tags = read_swf(swf)
        for fid in FACES:
            f = face(tags, fid)
            metrics = report['hud_metrics_restoration']['faces'][str(fid)]
            self.assertTrue(set(HANGUL) <= set(f['codes']))
            self.assertEqual(fingerprint(f, ASCII), metrics['ascii_fingerprint'])
            self.assertEqual(fingerprint(f, HANGUL), metrics['hangul_fingerprint'])
            self.assertEqual(hashlib.sha256(f['kerning']).hexdigest(), metrics['kerning_sha256'])
            self.assertEqual(f['metrics'].hex(), metrics['vertical_metrics_hex'])
            for label, values in metrics['label_advances'].items():
                self.assertEqual(label_width(f, label), values['original'])
