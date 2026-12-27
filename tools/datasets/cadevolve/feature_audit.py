"""Measure isolated CADEvolve primitive sizes in Garnet, without running any dataset code."""
import argparse
import ast
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess

REL = 1e-9
FRAME = dict(origin=[0, 0, 0], x=[1, 0, 0], y=[0, 1, 0], z=[0, 0, 1])


def literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return (-1 if isinstance(node.op, ast.USub) else 1) * literal(node.operand)
    raise ValueError("nonliteral")


def dimensions(call, count, allowed=()):
    if len(call.args) != count or any(k.arg not in allowed for k in call.keywords):
        raise ValueError("unsupported arguments")
    return tuple(literal(a) for a in call.args)


def recognize(call, aliases):
    def resolve(node):
        return aliases.get(node.id) if isinstance(node, ast.Name) else node

    def method(node):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            return node.func.attr

    op = method(call)
    if op not in ('box', 'sphere', 'cylinder', 'extrude'):
        return
    base = resolve(call.func.value)
    if op == 'extrude':
        h, = dimensions(call, 1, ('combine', 'both', 'clean'))
        both = next((k.value for k in call.keywords if k.arg == 'both'), ast.Constant(0))
        if not isinstance(both, ast.Constant) or both.value not in (0, 1):
            return
        h = abs(h) * (2 if both.value else 1)
        if method(base) == 'circle':
            r, = dimensions(base, 1)
            kind, size, op = 'cylinder', (r, h), 'circle.extrude'
        elif method(base) == 'rect':
            a, b = dimensions(base, 2, ('centered',))
            kind, size, op = 'box', (a, b, h), 'rect.extrude'
        else:
            return
        base = resolve(base.func.value)
    elif op == 'cylinder':
        h, r = dimensions(call, 2, ('centered', 'combine', 'clean'))
        kind, size = op, (r, h)
    else:
        kind = op
        size = dimensions(call, 3 if op == 'box' else 1, ('centered', 'combine', 'clean'))
    if method(base) != 'Workplane' or not isinstance(base.func.value, ast.Name) or base.func.value.id != 'cq':
        return
    if all(math.isfinite(x) and x > 0 for x in size):
        return op, kind, size


def features(source):
    # C-core often binds one operation per variable. Follow prior top-level
    # assignments only, with no expression evaluation or loop expansion.
    aliases = {}
    for stmt in ast.parse(source).body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
            aliases.clear()
            continue
        for call in ast.walk(stmt.value):
            if isinstance(call, ast.Call):
                try:
                    hit = recognize(call, aliases)
                except ValueError:
                    continue
                if hit:
                    yield call.lineno, hit
        aliases[stmt.targets[0].id] = stmt.value


def formula(kind, size):
    if kind == 'box':
        a, b, c = size
        return dict(size=size), a*b*c, 2*(a*b + a*c + b*c)
    if kind == 'cylinder':
        r, h = size
        return dict(radius=r, height=h), math.pi*r*r*h, 2*math.pi*r*(r+h)
    r, = size
    return dict(radius=r), 4*math.pi*r**3/3, 4*math.pi*r*r


def audit(path, proc):
    def ask(cmd, **args):
        proc.stdin.write(json.dumps(dict(cmd=cmd, **args)) + '\n')
        proc.stdin.flush()
        msg = json.loads(proc.stdout.readline())
        if 'ok' not in msg:
            raise ValueError(cmd)
        return msg['ok']

    rows = path.read_bytes()
    sources = set()
    probed = set()
    sizes = set()
    counts, failures = Counter(), []
    for row, line in enumerate(rows.splitlines(), 1):
        item = json.loads(line)
        digest = hashlib.sha256(item['code'].encode('utf8')).hexdigest()
        if digest != item['sha256']:
            raise ValueError(f'Source mismatch in row {row}')
        sources.add(digest)
        for line_num, (op, kind, size) in features(item['code']):
            probed.add(row)
            counts[op] += 1
            sizes.add((kind, size))
            kwargs, expected_v, expected_a = formula(kind, size)
            errors = []
            try:
                ask('reset')
                shape = ask(kind, frame=FRAME, **kwargs)
                if ask('check', s=shape):
                    errors.append('check')
                for cmd, expected in [('volume', expected_v), ('area', expected_a)]:
                    if not math.isclose(ask(cmd, s=shape), expected, rel_tol=REL):
                        errors.append(cmd)
            except ValueError as exc:
                errors.append(str(exc) if str(exc) in ('reset', kind, 'check', 'volume', 'area') else 'protocol')
            if errors:
                failures.append(dict(row=row, sha256=digest, line=line_num, errors=errors))
    total = sum(counts.values())
    return dict(scope='Literal primitive dimensions in an identity frame. No complete design replay.',
                sample_sha256=hashlib.sha256(rows).hexdigest(), rows=len(rows.splitlines()),
                distinct_sources=len(sources), rows_probed=len(probed), row_ids=sorted(probed),
                distinct_primitive_sizes=len(sizes), features=dict(counts), probes=total,
                passed=total-len(failures), failed=len(failures), failures=failures,
                relative_tolerance=REL)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample', type=Path)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    cmd = (['wsl.exe', '--exec'] if os.name == 'nt' else []) + [args.exe, '--conformance']
    with subprocess.Popen(cmd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        result = audit(args.sample, proc)
    if proc.returncode:
        raise SystemExit(proc.returncode)
    args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print({k: v for k, v in result.items() if k not in ('row_ids', 'failures')})
    raise SystemExit(int(not result['probes'] or result['failed'] > 0))
