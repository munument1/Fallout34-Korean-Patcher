"""Version-gated FO4 Papyrus display literals.

Only source- or bytecode-verified display literals are selected. The
compiled string table indices and whole-file fingerprints
are fixed. No instructions, names, offsets relative to an object, or other
string table entries are changed. Modified scripts are generated locally.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import struct

FILENAME = 'papyrus-ui-091213.json'
ALLOWED = {
    **{'scripts/f34cg/' + name + 'quest.pex': {'F34_CasinoGames - Main.ba2'}
       for name in ('blackjack', 'caravan', 'roulette', 'slots')},
    'scripts/f34p/nvsslink.pex': {'F34_NVSS - Main.ba2'},
    'scripts/f34s/atomicshopscript.pex': {'F34_Settlements - Main.ba2'},
    'scripts/f34wb/benchquest.pex': {'F34_Workbenches - Main.ba2'},
    **{'scripts/f34/' + name + '.pex': {'Fallout34 - Main.ba2', 'FalloutNV34 - Main.ba2'}
       for name in ('bootstrap', 'casino', 'companionframework', 'debugactions')},
    **{'scripts/f34/' + name + '.pex': {'Fallout34_2 - Main.ba2', 'FalloutNV34 - Main.ba2'}
       for name in ('nvstart', 'options', 'postgame', 'worldtour')},
    'scripts/f3/dlc02montgomeryscript.pex': {'Fallout34_2 - Main.ba2'},
    'scripts/fnv/nvdlc02narratorscript.pex': {'FalloutNV34_2 - Main.ba2'},
    'scripts/f34mp/controller.pex': set(),
}


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def parse_pex(raw: bytes):
    if len(raw) < 20 or raw[:8] != bytes.fromhex('dec057fa03090200'):
        raise ValueError('Unsupported FO4 PEX header')
    pos = 16

    def u16():
        nonlocal pos
        if pos + 2 > len(raw):
            raise ValueError('Truncated PEX string table')
        value = struct.unpack_from('<H', raw, pos)[0]
        pos += 2
        return value

    def string():
        nonlocal pos
        size = u16()
        if pos + size > len(raw):
            raise ValueError('Truncated PEX string')
        value = raw[pos:pos + size]
        pos += size
        return value

    for _ in range(3):
        string()
    count = u16()
    prefix = raw[:pos]
    strings = [string() for _ in range(count)]
    if pos >= len(raw):
        raise ValueError('Missing PEX bytecode')
    return prefix, strings, raw[pos:]


def load_papyrus_rules(data_dir: Path):
    path = data_dir / FILENAME
    if not path.is_file():
        return {}
    doc = json.loads(path.read_text('utf8'))
    names = [name.casefold() for name in doc['scripts']]
    if (doc.get('schema') != 2 or len(set(names)) != len(names)
        or not set(names) <= set(ALLOWED)):
        raise ValueError('Unexpected PEX translation target')
    for name, rules in doc['scripts'].items():
        archives = rules['archives']
        if (not isinstance(archives, list) or len(set(archives)) != len(archives)
            or set(archives) != ALLOWED[name.casefold()]):
            raise ValueError('Unexpected PEX archive mapping')
        if not re.fullmatch('[0-9a-f]{64}', rules['source_sha256']):
            raise ValueError('Invalid PEX fingerprint')
        seen = set()
        for r in rules['strings']:
            n, h, ko = r['index'], r['before_sha256'], r['korean']
            if (not isinstance(n, int) or not 0 <= n < 65536 or n in seen
                or not re.fullmatch('[0-9a-f]{64}', h)
                or not re.search('[가-힣]', ko) or '\0' in ko or '\ufffd' in ko
                or len(ko.encode('utf8')) > 65535):
                raise ValueError('Invalid PEX display mapping')
            seen.add(n)
    return doc['scripts']


def translate_pex(raw: bytes, rules: dict):
    if _digest(raw) != rules['source_sha256']:
        raise ValueError('Different PEX source version')
    prefix, strings, suffix = parse_pex(raw)
    result = strings[:]
    for row in rules['strings']:
        i = row['index']
        if i >= len(strings) or _digest(strings[i]) != row['before_sha256']:
            raise ValueError('PEX string identity mismatch')
        result[i] = row['korean'].encode('utf8')
    new = prefix + b''.join(struct.pack('<H', len(s)) + s for s in result) + suffix
    p, s, tail = parse_pex(new)
    if p != prefix or s != result or tail != suffix:
        raise ValueError('PEX round-trip failed')
    return new
