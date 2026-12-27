"""Fetch a fixed CADEvolve sample as inert JSONL. Never import the sampled programs."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile
from urllib.request import Request, urlopen

REVISION = '7543a3c1103b72c71f40ec71d6cacd1a50a77a16'
URL = f'https://huggingface.co/datasets/kulibinai/cadevolve/resolve/{REVISION}/cadevolve.tar'
TOTAL = 4_732_815_360
MIB = 1 << 20
WINDOWS = (
    ('C', 2000, '00c8e8079d21bd106f74665ef46064f2bf02cbe221a8c6d99e4c8bf599034835'),
    ('P', 1750, 'a5c5afca6c06f995f5ef2fb8a5e724512602be366d13664670e7f43e6bf571b2'),
)
EXPECTED = '0afe8c6f7b91c9c2fab835dbe090fa9ea1b3f87ae2f058c29294527995e4a2c7'


def fetch(start, length):
    end = start + length - 1
    req = Request(URL, headers={'Range': f'bytes={start}-{end}'})
    with urlopen(req, timeout=45) as res:
        if res.status != 206 or res.headers.get('Content-Range') != f'bytes {start}-{end}/{TOTAL}':
            raise ValueError('Unexpected byte range')
        data = res.read(length + 1)
        if len(data) != length:
            raise ValueError('Truncated response')
        return data


def members(data, split):
    """Read complete regular files from these two verified, block-aligned tar slices."""
    prefix = f'./CADEvolve-{split}/CADEvolve-{split}-core/'
    for pos in range(0, len(data), 512):
        block = data[pos:pos+512]
        if block[257:262] != b'ustar':
            continue
        info = tarfile.TarInfo.frombuf(block, 'utf8', 'strict')
        if not info.isfile() or not info.name.startswith(prefix):
            continue
        name = info.name
        # In these slices each GNU long filename occupies one block before its header.
        if pos >= 1024 and data.startswith(b'././@LongLink', pos-1024):
            name = data[pos-512:pos].split(b'\0')[0].decode('utf8')
        if not name.startswith(prefix) or not name.endswith('.py'):
            continue
        if not 0 < info.size <= 65536 or pos + 512 + info.size > len(data):
            continue
        raw = data[pos + 512:pos + 512 + info.size]
        code = raw.decode('utf8')
        methods = sorted({n.func.attr for n in ast.walk(ast.parse(code))
                          if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)})
        yield dict(id=name[2:], split=split, sha256=hashlib.sha256(raw).hexdigest(),
                   methods=methods, code=code)


def sample():
    for split, offset, digest in WINDOWS:
        data = fetch(offset * MIB, MIB)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Unexpected bytes for split {split}')
        yield from members(data, split)


if __name__ == '__main__':
    rows = list(sample())
    if len({row['id'] for row in rows}) != len(rows):
        raise ValueError('Duplicate archive entries')
    payload = ''.join(json.dumps(row, sort_keys=True, separators=(',', ':')) + '\n'
                      for row in rows).encode('utf8')
    if hashlib.sha256(payload).hexdigest() != EXPECTED:
        raise ValueError('Sample does not match the verified JSONL digest')
    Path('sample.jsonl').write_bytes(payload)
    print(Counter(row['split'] for row in rows))
    print('sample.jsonl', EXPECTED)
