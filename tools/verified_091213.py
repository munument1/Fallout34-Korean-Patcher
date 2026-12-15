"""Version-scoped, exact text-fingerprint deltas for Fallout34 0.9.213.

No game assets are bundled. Optional add-ons with changed master lists are
not patched. Different source hashes may reuse only matching identity/text.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib
from runtime_esm_writer import ALLOWED_TEXT, FIELD, HEADER, inspect_structure, sha256, write_copy

FILENAME = 'verified-091213.json'
HASH = re.compile(r'[0-9a-f]{64}')
PLUGIN_NAME = re.compile(r'F34(?:_|Online)[A-Za-z0-9_ .-]*\.(?:esp|esl)', re.IGNORECASE)


def load_rules(data_dir):
    doc = json.loads((data_dir / FILENAME).read_text('utf8'))
    if doc['schema'] != 1 or doc['converter_version'] != '0.9.213':
        raise ValueError('Unsupported 0.9.213 translation schema')
    if set(doc['games']) != {'fo3', 'fnv'} or any(not PLUGIN_NAME.fullmatch(n) for n in doc['plugins']):
        raise ValueError('Invalid 0.9.213 translation targets')
    for meta in [*doc['games'].values(), *doc['plugins'].values()]:
        if not HASH.fullmatch(meta['source_sha256']):
            raise ValueError('Invalid source fingerprint')
        rows_to_plan(meta['rows'])
    if any(r.get('exact_source_only') for meta in doc['plugins'].values() for r in meta['rows']):
        raise ValueError('Exact identity migration is supported only for main ESMs')
    return doc


def rows_to_plan(rows):
    plan, ids = {}, {}
    for row in rows:
        key = (int(row['id'], 16), row['type'], row['field'], row['index'])
        h, t, edid = row['before_sha256'], row['korean'], row['edid']
        if (not 0 <= key[0] <= 0xffffffff or len(key[1]) != 4 or
            key[1] in ('TES4', 'LAND', 'GRUP') or key[2].encode('ascii') not in ALLOWED_TEXT
            or not isinstance(key[3], int) or key[3] < 0 or not HASH.fullmatch(h)
            or not isinstance(row.get('exact_source_only', False), bool)
            or not t or '\0' in t or '\ufffd' in t or not re.search('[가-힣]', t)
            or (edid is not None and (not isinstance(edid, str) or edid != edid.casefold()))):
            raise ValueError(f'Invalid 0.9.213 field: {key}')
        if key in plan or (key[:2] in ids and ids[key[:2]] != edid):
            raise ValueError(f'Duplicate or conflicting 0.9.213 field: {key}')
        plan[key] = (h, t.encode('utf8') + b'\0')
        ids[key[:2]] = edid
    return plan, ids


def merge_main(plan, ids, meta, *, source_sha256=None):
    extra, extra_ids = rows_to_plan(meta['rows'])
    exact = {(int(r['id'], 16), r['type'], r['field'], r['index'])
             for r in meta['rows'] if r.get('exact_source_only')}
    applied = 0
    for key, (h, b) in extra.items():
        if key in exact and source_sha256 != meta['source_sha256']:
            continue
        edid = extra_ids[key[:2]]
        if key[:2] in ids and ids[key[:2]] != edid:
            # An exact-version map marker gained an EditorID. Permit only
            # an identical old field translation, not a different record or
            # a broad override of other fields sharing this identity.
            if (key in exact and key[1:4] == ('REFR', 'FULL', 0)
                and key in plan and plan[key] == (h, b)
                and all(k == key or k[:2] != key[:2] for k in plan)):
                ids[key[:2]] = edid
                applied += 1
                continue
            raise ValueError(f'Conflicting 0.9.213 EditorID: {key}')
        if key in plan:
            before, existing = plan[key]
            choices = (dict(before) if isinstance(before, dict) else
                       {x: existing for x in ([before] if isinstance(before, str) else before)})
            if h in choices and choices[h] != b:
                raise ValueError(f'Conflicting 0.9.213 translation: {key}')
            choices[h] = b
            plan[key] = (choices, existing)
        else:
            plan[key] = (h, b)
        ids[key[:2]] = edid
        applied += 1
    return applied


def get_masters(path):
    with path.open('rb') as f:
        header = f.read(24)
        if len(header) != 24:
            raise ValueError('Truncated plugin header')
        tag, n, flags, *_ = HEADER.unpack(header)
        if tag != b'TES4' or flags & (0x80 | 0x40000) or n > 1024 * 1024:
            raise ValueError('Unsupported plugin header')
        raw = f.read(n)
    if len(raw) != n:
        raise ValueError('Truncated plugin header payload')
    masters = []
    pos = 0
    while pos < len(raw):
        if pos + 6 > len(raw):
            raise ValueError('Truncated TES4 subrecord')
        tag, size = FIELD.unpack_from(raw, pos)
        pos += 6
        if tag == b'XXXX' or pos + size > len(raw):
            raise ValueError('Invalid TES4 subrecord')
        if tag == b'MAST':
            masters.append(raw[pos:pos+size].rstrip(b'\0').decode('ascii').casefold())
        pos += size
    return masters


def patch_plugin(source, dest, meta, *, legacy_plan=None, legacy_ids=None):
    expected = [x.casefold() for x in meta['masters']]
    if get_masters(source) != expected:
        return {'status': 'different_masters', 'translated_fields': 0}
    before_hash = sha256(source)
    exact = before_hash == meta['source_sha256']
    plan, ids = rows_to_plan(meta['rows'])
    if legacy_plan:
        # The existing EDID-aware settlement translator knows the current
        # record positions. Keep its proven matches, even if generated IDs moved.
        for key in list(plan):
            if key[:2] in legacy_ids and ids[key[:2]] != legacy_ids[key[:2]]:
                del plan[key]
        plan.update(legacy_plan)
        ids.update(legacy_ids)
    if not plan:
        return {'status': 'no_translations', 'translated_fields': 0}
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = write_copy(source, dest, plan, ids, allow_changed=not exact)
    if (sha256(source) != before_hash or inspect_structure(source) != inspect_structure(dest)):
        raise ValueError(f'Plugin structure/source changed: {source.name}')
    if exact and (info['changed_fields'] != len(plan) or info['duplicate_target_records']):
        raise ValueError(f'Incomplete 0.9.213 patch: {source.name}')
    if not info['changed_fields']:
        dest.unlink()
    return {'status': 'translated' if info['changed_fields'] else 'no_matching_fields',
            'reference_source': exact, 'translated_fields': info['changed_fields'],
            'unmatched_fields': info['unmatched_fields'],
            'already_translated_fields': info['already_translated_fields'],
            'unreviewed_reference_candidates': meta['unreviewed_candidates'],
            'unmatched_reasons': info['unmatched_reasons']}


def extract_members(archive, wanted):
    """Read only named GNRL members, no archive paths are written to disk."""
    normalized = {x.replace('\\', '/').casefold(): x for x in wanted}
    size = archive.stat().st_size
    out = {}
    with archive.open('rb') as f:
        h = f.read(24)
        if len(h) != 24:
            raise ValueError('Truncated BA2 header')
        magic, version, kind, count, name_offset = struct.unpack('<4sI4sIQ', h)
        if (magic != b'BTDX' or kind != b'GNRL' or version not in (1, 7, 8)
            or count > 2_000_000 or not 24 + 36 * count <= name_offset <= size):
            raise ValueError('Unsupported BA2 GNRL archive')
        records = [struct.unpack('<I4sIIQIII', f.read(36)) for _ in range(count)]
        f.seek(name_offset)
        entries = {}
        for rec in records:
            raw = f.read(2)
            if len(raw) != 2:
                raise ValueError('Truncated BA2 name length')
            n = struct.unpack('<H', raw)[0]
            raw = f.read(n)
            if len(raw) != n:
                raise ValueError('Truncated BA2 name')
            name = raw.decode('ascii').replace('\\', '/').casefold()
            if name in normalized:
                if name in entries:
                    raise ValueError('Duplicate BA2 member')
                entries[name] = rec
        for name, rec in entries.items():
            offset, packed, unpacked = rec[4:7]
            length = packed or unpacked
            if (unpacked > 32 * 1024 * 1024 or length > 32 * 1024 * 1024
                or offset < 24 + 36 * count or offset + length > name_offset):
                raise ValueError('BA2 resource exceeds safe bounds')
            f.seek(offset)
            raw = f.read(length)
            if len(raw) != length:
                raise ValueError('Truncated BA2 member')
            if packed:
                d = zlib.decompressobj()
                raw = d.decompress(raw, unpacked + 1)
                if not d.eof or d.unconsumed_tail or d.unused_data:
                    raise ValueError('Invalid BA2 compressed member')
            if len(raw) != unpacked:
                raise ValueError('BA2 resource size mismatch')
            out[normalized[name]] = raw
    return out

