"""Restore FO4 HUD font metrics without dropping Noto's full Hangul repertoire.

Only DefineFont3 IDs 7/8 are edited. Printable ASCII uses original outlines,
advances, bounds and kerning. Hangul retains Noto outlines (horizontal affine
scaling only); advance and ink-right are fitted to the old Korean face.
"""
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct
import subprocess
import tempfile
import zlib

from preserve_fo4_hud_digits import read_font, read_swf

ROOT = Path(__file__).resolve().parents[1]
REL = 'Interface/fonts_en.swf'
SOURCE_COMMIT = 'eb398887d836c364ad72d52e9f5b06b7097a2f79'
SOURCE_SHA256 = '2a9499eef3ee02282625805579293e6d5b8a11be678476994e685e5bd013f099'
FACES = (7, 8)
ASCII = range(32, 127)
HANGUL = range(0xAC00, 0xD7A4)
LABELS = ('HP', 'AP', '방사능', 'RADS', '+123', '030', '035')
FIELDS = ('shapes', 'advances', 'bounds')


class Bits:
    def __init__(self, data):
        self.value = int.from_bytes(data, 'big')
        self.left = 8 * len(data)

    def get(self, n, signed=False):
        if n < 0 or n > self.left:
            raise ValueError('Truncated SWF bit field')
        self.left -= n
        v = (self.value >> self.left) & ((1 << n) - 1)
        if signed and n and v & (1 << (n - 1)):
            v -= 1 << n
        return v


class Writer:
    def __init__(self):
        self.value = self.size = 0

    def put(self, n, v):
        if n < 0 or v < 0 or v >= 1 << n:
            raise ValueError('SWF unsigned bit field overflow')
        self.value = (self.value << n) | v
        self.size += n

    def signed(self, n, v):
        if not n or not -(1 << (n - 1)) <= v < (1 << (n - 1)):
            raise ValueError('SWF signed bit field overflow')
        self.put(n, v & ((1 << n) - 1))

    def data(self):
        pad = -self.size % 8
        return (self.value << pad).to_bytes((self.size + pad) // 8, 'big')


def signed_bits(*values):
    return max(1, *(v.bit_length() + 1 if v >= 0
                    else (~v).bit_length() + 1 for v in values))


def read_rect(data):
    r = Bits(data)
    n = r.get(5)
    return tuple(r.get(n, True) for _ in range(4))


def write_rect(values):
    w = Writer()
    n = signed_bits(*values)
    if n > 31:
        raise ValueError('RECT overflow')
    w.put(5, n)
    for v in values:
        w.signed(n, v)
    return w.data()


def scale_shape(data, ratio):
    """Scale a glyph SHAPE (not DefineShape) in X, retaining curves/styles."""
    if ratio == 1:
        return data
    r, w = Bits(data), Writer()
    fill, line = r.get(4), r.get(4)
    w.put(4, fill)
    w.put(4, line)
    x = 0

    def dx_scaled(dx):
        nonlocal x
        old = round(x * ratio)
        x += dx
        return round(x * ratio) - old

    while True:
        edge = r.get(1)
        w.put(1, edge)
        if not edge:
            flags = r.get(5)
            w.put(5, flags)
            if not flags:
                if r.get(r.left):
                    raise ValueError('Unexpected trailing glyph data')
                return w.data()
            if flags & 16:
                raise ValueError('Unexpected NewStyles in font glyph')
            if flags & 1:
                n = r.get(5)
                x, y = r.get(n, True), r.get(n, True)
                nx = round(x * ratio)
                bits = signed_bits(nx, y)
                if bits > 31:
                    raise ValueError('MoveTo overflow')
                w.put(5, bits)
                w.signed(bits, nx)
                w.signed(bits, y)
            for flag, n in ((2, fill), (4, fill), (8, line)):
                if flags & flag:
                    w.put(n, r.get(n))
        else:
            straight = r.get(1)
            w.put(1, straight)
            n = r.get(4) + 2
            if straight:
                general = r.get(1)
                if general:
                    dx, dy = r.get(n, True), r.get(n, True)
                else:
                    vertical = r.get(1)
                    dx, dy = (0, r.get(n, True)) if vertical else (r.get(n, True), 0)
                dx = dx_scaled(dx)
                bits = max(2, signed_bits(dx, dy))
                if bits > 17:
                    raise ValueError('Straight edge overflow')
                w.put(4, bits - 2)
                if dx and dy:
                    w.put(1, 1)
                    w.signed(bits, dx)
                    w.signed(bits, dy)
                else:
                    w.put(1, 0)
                    w.put(1, int(dx == 0))
                    w.signed(bits, dy if dx == 0 else dx)
            else:
                a, b, c, d = (r.get(n, True) for _ in range(4))
                a, c = dx_scaled(a), dx_scaled(c)
                bits = max(2, signed_bits(a, b, c, d))
                if bits > 17:
                    raise ValueError('Curved edge overflow')
                w.put(4, bits - 2)
                for v in (a, b, c, d):
                    w.signed(bits, v)


def face(tags, fid):
    bodies = [b for t, b in tags if t == 75 and b[:2] == struct.pack('<H', fid)]
    if len(bodies) != 1:
        raise ValueError(f'Expected one DefineFont3 face {fid}')
    f = read_font(bodies[0], fid, allow_digit_kerning=True)
    if f['prefix'][5:-2].rstrip(b'\0') != b'Roboto Condensed':
        raise ValueError(f'Unexpected alias for face {fid}')
    if bool(f['prefix'][2] & 1) != (fid == 7):
        raise ValueError(f'Unexpected bold flag for face {fid}')
    return f


def pairs(font):
    fmt = '<' + font['code_fmt'] * 2 + 'h'
    return {(a, b): n for a, b, n in struct.iter_unpack(fmt, font['kerning'][2:])}


def encode_pairs(font, items):
    fmt = '<' + font['code_fmt'] * 2 + 'h'
    return struct.pack('<H', len(items)) + b''.join(
        struct.pack(fmt, a, b, n) for (a, b), n in sorted(items.items()))


def encode_font(f):
    count = len(f['codes'])
    offsets = [(count + 1) * struct.calcsize(f['offsets'])]
    for s in f['shapes']:
        offsets.append(offsets[-1] + len(s))
    return (f['prefix'] + struct.pack('<' + f['offsets'] * (count + 1), *offsets)
            + b''.join(f['shapes'])
            + struct.pack('<' + f['code_fmt'] * count, *f['codes'])
            + f['metrics'] + struct.pack('<' + 'H' * count, *f['advances'])
            + b''.join(f['bounds']) + f['kerning'])


def label_width(font, label):
    indices = {c: i for i, c in enumerate(font['codes'])}
    codes = list(map(ord, label))
    if not all(c in indices for c in codes):
        return None
    kern = pairs(font)
    return sum(font['advances'][indices[c]] for c in codes) + sum(
        kern.get(p, 0) for p in zip(codes, codes[1:]))


def fingerprint(font, codes):
    h = hashlib.sha256()
    idx = {c: i for i, c in enumerate(font['codes'])}
    for c in codes:
        i = idx[c]
        h.update(struct.pack('<HH', c, font['advances'][i]))
        for k in ('shapes', 'bounds'):
            b = font[k][i]
            h.update(struct.pack('<I', len(b)) + b)
    return h.hexdigest()


def restore_face(old, current):
    oi = {c: i for i, c in enumerate(old['codes'])}
    ci = {c: i for i, c in enumerate(current['codes'])}
    if not set(ASCII) <= oi.keys() or not (set(ASCII) | set(HANGUL)) <= ci.keys():
        raise ValueError('Missing required ASCII or Hangul glyphs')
    if not set(map(ord, '방사능')) <= oi.keys():
        raise ValueError('Original HUD label is not fully present')
    old_adv = {c: old['advances'][oi[c]] for c in HANGUL if c in oi}
    if not old_adv or any(not 0 < n < 32768 for n in old_adv.values()):
        raise ValueError('Invalid original Hangul advance metrics')
    fallback = round(statistics.median(old_adv.values()))
    fixed = {**current, **{k: list(current[k]) for k in FIELDS}}
    ascii_changed = hangul_advance_changed = hangul_scaled = 0
    min_ratio = max_ratio = Fraction(1)
    for c in ASCII:
        i, j = ci[c], oi[c]
        ascii_changed += any(current[k][i] != old[k][j] for k in FIELDS)
        for k in FIELDS:
            fixed[k][i] = old[k][j]
    for c in HANGUL:
        i = ci[c]
        advance = current['advances'][i]
        target = old_adv.get(c, fallback)
        if not 0 < advance < 32768:
            raise ValueError(f'Invalid Noto advance U+{c:04X}')
        xmin, xmax, ymin, ymax = read_rect(current['bounds'][i])
        ratio = Fraction(target, advance)
        if c in oi:
            _, old_right, _, _ = read_rect(old['bounds'][oi[c]])
            # Ignore absent/placeholder bounds. Never enlarge ink past the old right edge.
            if old_right > 0 and xmax > 0:
                ratio = min(ratio, Fraction(old_right, xmax))
        elif xmax > 0:
            ratio = min(ratio, Fraction(target, xmax))
        if not Fraction(1, 2) <= ratio <= Fraction(2):
            raise ValueError(f'Unsafe glyph scale U+{c:04X}: {float(ratio):.3f}')
        min_ratio, max_ratio = min(min_ratio, ratio), max(max_ratio, ratio)
        hangul_advance_changed += advance != target
        fixed['advances'][i] = target
        if ratio != 1:
            fixed['shapes'][i] = scale_shape(current['shapes'][i], ratio)
            fixed['bounds'][i] = write_rect((math.floor(xmin * ratio),
                                           math.ceil(xmax * ratio), ymin, ymax))
            hangul_scaled += 1
    touched = set(ASCII) | set(HANGUL)
    # Original kerning for restored ASCII/Hangul; unrelated pairs unchanged.
    kp = {p: n for p, n in pairs(current).items() if not touched.intersection(p)}
    kp.update({p: n for p, n in pairs(old).items()
               if touched.intersection(p) and set(p) <= ci.keys()})
    fixed['kerning'] = encode_pairs(fixed, kp)
    # Old label advance totals must match exactly. Individual glyph bounds
    # cannot exceed original right edge when actual old bounds exist.
    widths = {label: {k: label_width(f, label) for k, f in
                      [('original', old), ('before', current), ('after', fixed)]}
              for label in LABELS}
    for label, v in widths.items():
        if v['original'] is None or v['original'] != v['after']:
            raise ValueError(f'Label advance mismatch: {label}: {v}')
    for c in HANGUL:
        if fixed['advances'][ci[c]] != old_adv.get(c, fallback):
            raise ValueError('Hangul advance mismatch')
    for c in ci.keys() - touched:
        i = ci[c]
        if any(fixed[k][i] != current[k][i] for k in FIELDS):
            raise ValueError(f'Unrelated glyph changed U+{c:04X}')
    if fixed['codes'] != current['codes'] or fixed['metrics'] != current['metrics']:
        raise ValueError('Glyph coverage or vertical metrics changed')
    report = {
        'original_hangul_count': len(old_adv), 'full_hangul_count': len(HANGUL),
        'fallback_hangul_advance': fallback, 'ascii_changed': ascii_changed,
        'hangul_advance_changed': hangul_advance_changed, 'hangul_scaled': hangul_scaled,
        'horizontal_scale_range': [float(min_ratio), float(max_ratio)],
        'label_advances': widths,
        'ascii_fingerprint': fingerprint(fixed, ASCII),
        'hangul_fingerprint': fingerprint(fixed, HANGUL),
        'kerning_sha256': hashlib.sha256(fixed['kerning']).hexdigest(),
        'vertical_metrics_hex': fixed['metrics'].hex(),
    }
    if report['ascii_fingerprint'] != fingerprint(old, ASCII):
        raise ValueError('Original ASCII did not roundtrip')
    return fixed, report


def preserve_hud_metrics(source, destination):
    """Patch a rebuilt SWF from a known original source; preserve other tags."""
    _, old_tags = read_swf(source)
    header, tags = read_swf(destination)
    replacements, report = {}, {}
    for fid in FACES:
        old, current = face(old_tags, fid), face(tags, fid)
        fixed, info = restore_face(old, current)
        body = encode_font(fixed)
        if read_font(body, fid, allow_digit_kerning=True) != fixed:
            raise ValueError(f'Font {fid} serialization mismatch')
        replacements[fid] = body
        report[str(fid)] = info
    updated = [(t, replacements.get(int.from_bytes(b[:2], 'little'), b)
                if t == 75 else b) for t, b in tags]
    payload = bytearray(header[8:])
    for t, b in updated:
        payload.extend(struct.pack('<HI', t << 6 | 63, len(b)))
        payload.extend(b)
    data = (b'CWS' + header[3:4] + struct.pack('<I', len(payload) + 8)
            + zlib.compress(payload, 9))
    destination.write_bytes(data)
    new_header, new_tags = read_swf(destination)
    if new_header[8:] != header[8:] or new_tags != updated:
        raise ValueError('SWF tag roundtrip mismatch')
    return report


def apply():
    source = subprocess.check_output(
        ['git', 'show', f'{SOURCE_COMMIT}:assets/fo4_korean/{REL}'], cwd=ROOT)
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError('Unexpected original SWF')
    dest = ROOT / 'assets/fo4_korean' / REL
    index_path = ROOT / 'assets/fo4_korean_sources.json'
    report_path = ROOT / 'docs/FONT_REBUILD_REPORT.json'
    index = json.loads(index_path.read_text('utf-8'))
    report = json.loads(report_path.read_text('utf-8'))
    before = dest.read_bytes()
    old_hash = hashlib.sha256(before).hexdigest()
    if old_hash != index['files'][REL]:
        raise ValueError('Bundled SWF hash mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        original, candidate = Path(tmp) / 'original.swf', Path(tmp) / 'candidate.swf'
        original.write_bytes(source)
        candidate.write_bytes(before)
        faces = preserve_hud_metrics(original, candidate)
        result = candidate.read_bytes()
        digest = hashlib.sha256(result).hexdigest()
        entry = report['files'][REL]
        entry['result_sha256'] = digest
        entry['result_bytes'] = len(result)
        entry['hud_metrics_restoration'] = {
            'source_commit': SOURCE_COMMIT, 'source_sha256': SOURCE_SHA256,
            'previous_sha256': old_hash, 'faces': faces, 'in_game_verified': False,
            'unchanged_unrelated_fonts_and_tags': True,
        }
        print(json.dumps(entry['hud_metrics_restoration'], ensure_ascii=False, indent=2))
        dest.write_bytes(result)
        index['files'][REL] = digest
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('HUD metrics candidate SHA256:', digest)


if __name__ == '__main__':
    apply()
