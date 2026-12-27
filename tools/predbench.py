"""Compare native Garnet determinant signs with fixed cases and independent exact arithmetic.

Use Linux or WSL with Python 3.10+. See docs/predbench.md for data credits.
The only network requests fetch the pinned four text fixtures and their MIT license.
"""

import argparse
import hashlib
import itertools
import json
import math
import random
import struct
import subprocess
import tempfile
from pathlib import Path
from urllib.request import urlopen

REV = "654f34cb8cdb3ae21bf59ef3472f92652942cd74"
BASE = f"https://raw.githubusercontent.com/georust/robust/{REV}"
DIM = {"orient2d": 2, "orient3d": 3, "incircle": 2, "insphere": 3}
DIGEST = {
    "LICENSE-MIT": "ddb606a4226673241b8dedb155a25b271178d028a2bf74c90ee47fe495f4d9bc",
    "orient2d.txt": "46098649d40faec33f7655eefe819e7bf91739abba8e05b868fb4ceeb3260237",
    "orient3d.txt": "41748b47d755700ee83f36ccced66c8f0a6e60e4187eba97a522eb9b06952c74",
    "incircle.txt": "0e6d60367db258d34c1e8f59685996eca9e22db49296447fec96d5c6c3b8b20c",
    "insphere.txt": "94c99bafb73050d33a3c6a4d43cb83eed46459db3bd1a99df9ff9919a5703b58",
}
SEED = 0xD1A60A1


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(root, offline):
    root.mkdir(parents=True, exist_ok=True)
    for name, digest in DIGEST.items():
        target = root / name
        if not target.is_file() and not offline:
            location = name if name == "LICENSE-MIT" else f"fixtures/{name}"
            with urlopen(f"{BASE}/{location}", timeout=60) as response:
                data = response.read(512000)
            if sha(data) != digest:
                raise ValueError(f"download hash mismatch for {name}")
            with target.open("xb") as output:
                output.write(data)
        if sha(target.read_bytes()) != digest:
            raise ValueError(f"cache hash mismatch for {name}")


def polarity(x):
    return (x > 0) - (x < 0)


def translated(kind, coords):
    # Subtract the last point before forming any lift. For the circle and
    # sphere determinants the translation adds multiples of other columns.
    n = DIM[kind]
    out = []
    for i in range(0, len(coords) - n, n):
        row = [coords[i + j] - coords[j - n] for j in range(n)]
        if kind.startswith("in"):
            row.append(sum(x * x for x in row))
        out.append(row)
    return out


def exact(kind, coords):
    # A shared power-of-two denominator turns the input into Python ints.
    # Bareiss elimination is independent of Garnet's permutation expansion.
    ratios = [v.as_integer_ratio() for v in coords]
    scale = max(d for _, d in ratios)
    rows = translated(kind, [p * (scale // d) for p, d in ratios])
    n = len(rows)
    previous = parity = 1
    for k in range(n - 1):
        j = next((j for j in range(k, n) if rows[j][k]), None)
        if j is None:
            return 0
        if j != k:
            rows[k], rows[j] = rows[j], rows[k]
            parity = -parity
        pivot = rows[k][k]
        for i in range(k + 1, n):
            for j in range(k + 1, n):
                rows[i][j] = (rows[i][j] * pivot - rows[i][k] * rows[k][j]) // previous
        previous = pivot
    return parity * polarity(rows[-1][-1])


def approximate(rows):
    # Deliberately ordinary binary64 arithmetic, with no error controls.
    if len(rows) == 1:
        return rows[0][0]
    return sum(
        (-x if j % 2 else x) * approximate([r[:j] + r[j + 1 :] for r in rows[1:]])
        for j, x in enumerate(rows[0])
    )


def bits(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


def query(kind, values):
    return kind + " " + " ".join(f"bits={bits(v)}" for v in values)


def fixtures(path, kind):
    cases = []
    for line in (path / f"{kind}.txt").read_text().splitlines():
        index, *tokens, result = line.split()
        coords = list(map(float, tokens))
        label = int(result)
        if exact(kind, coords) != label:
            raise ValueError(
                f"upstream label disagrees with exact determinant at {kind} {index}"
            )
        cases.append((kind + " " + " ".join(tokens), label, coords))
    if len(cases) != 1000:
        raise ValueError(f"unexpected case count for {kind}")
    return cases


def rescaled(kind, fixtures):
    # No change of shape in these cases. Scaling is exact and positive,
    # swapping the first two points reverses the sign.
    n = DIM[kind]
    for j in range(96):
        exp = -903 + 19 * j
        for _, label, values in fixtures:
            coords = [math.ldexp(x, exp) for x in values]
            if j % 2:
                coords[: 2 * n] = coords[n : 2 * n] + coords[:n]
            yield query(kind, coords), -label if j % 2 else label, None


def binary64(kind):
    # Exercise subnormals, both zeros, large power gaps and mixed signs.
    rng = random.Random(SEED)
    edge = [
        0.0,
        -0.0,
        math.ulp(0.0),
        -math.ulp(0.0),
        math.ldexp(1.0, -1022),
        float.fromhex("0x1.fffffffffffffp+1023"),
        -float.fromhex("0x1.fffffffffffffp+1023"),
    ]

    def draw():
        if rng.randrange(4) == 0:
            return rng.choice(edge)
        raw = rng.getrandbits(64)
        if ((raw >> 52) & 2047) == 2047:
            raw ^= 1 << 52
        return struct.unpack(">d", struct.pack(">Q", raw))[0]

    n = DIM[kind]
    for _ in range(1024):
        coords = [draw() for _ in range(n * (n + 1 + int(kind.startswith("in"))))]
        yield query(kind, coords), exact(kind, coords), coords


def boundary(kind):
    # Exact coplanarity, cocircularity and cosphericity, then a one-ulp
    # change to one coordinate. Include translations and arbitrary scales.
    rng = random.Random(SEED + 1)
    for i in range(16384):
        exp = rng.randrange(-1000, 995)
        r = rng.randrange(1, 10000)
        n = DIM[kind]
        origin = [rng.randrange(-20000, 20001) for _ in range(n)]
        if kind == "orient2d":
            rows = [(-r, -r), (r, r), (0, 0)]
        elif kind == "orient3d":
            rows = [(r, 0, r), (0, r, r), (-r, -r, -2 * r), (0, 0, 0)]
        elif kind == "incircle":
            rows = [(r, 0), (0, r), (-r, 0), (0, -r)]
        else:
            rows = [(r, 0, 0), (0, r, 0), (0, 0, r), (-r, 0, 0), (0, 0, -r)]
        coords = [
            math.ldexp(start + x, exp)
            for row in rows
            for start, x in zip(origin, row, strict=True)
        ]
        if i % 3:
            coords[-1] = math.nextafter(
                coords[-1], math.inf if i % 3 == 1 else -math.inf
            )
        yield query(kind, coords), exact(kind, coords), coords


def lattice():
    # Plane sweep near the line x=y. The exact determinant is 12*(y-x).
    choices = [0.5 + i * math.ulp(0.5) for i in range(512)]
    for x, y in itertools.product(choices, repeat=2):
        coords = [x, y, 12.0, 12.0, 24.0, 24.0]
        yield query("orient2d", coords), polarity(y - x), coords


def grid():
    values = (-500000, -499999, -2, -1, 0, 1, 499999, 500000)
    for a, b, c, d, e, f in itertools.product(values, repeat=6):
        yield (
            f"grid {a} {b} {c} {d} {e} {f}",
            a * d + c * f + e * b - c * b - e * d - a * f,
            None,
        )


def near_grid():
    # Adjacent products differ by one even at the coordinate limits.
    for n in range(967233, 1000001):
        a, b = -500000, -500000
        c, d = a + n, b + n - 1
        e, f = c - 1, d - 1
        if n % 2:
            c, d, e, f = e, f, c, d
        yield f"grid {a} {b} {c} {d} {e} {f}", 1 if n % 2 else -1, None


def outside():
    for i, v in itertools.product(
        range(6), [-(1 << 63), -500001, 500001, (1 << 63) - 1]
    ):
        values = ["0"] * 6
        values[i] = str(v)
        yield "grid " + " ".join(values), "out", None


def compare(exe, src, label, cases):
    digest = hashlib.sha256()
    report = {"cases": 0, "wrong": 0, "first_failures": []}
    batch = []

    def check():
        payload = ("\n".join(q for q, _ in batch) + "\n").encode()
        digest.update(payload)
        src.write_bytes(payload)
        run = subprocess.run(
            [exe, "--predicates", src],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        if run.returncode:
            raise RuntimeError(f"{label} command failed: {run.stderr}")
        for (line, expected), got in zip(batch, run.stdout.splitlines(), strict=True):
            report["cases"] += 1
            if got != str(expected):
                report["wrong"] += 1
                if len(report["first_failures"]) < 3:
                    report["first_failures"].append(
                        {
                            "index": report["cases"],
                            "query": line,
                            "expected": expected,
                            "got": got,
                        }
                    )
        batch.clear()

    for line, expected, values in cases:
        batch.append((line, expected))
        if values is not None:
            value = approximate(translated(line.split(" ", 1)[0], values))
            key = (
                "float_nonfinite"
                if not math.isfinite(value)
                else ("float_wrong" if polarity(value) != expected else "float_correct")
            )
            report[key] = report.get(key, 0) + 1
        if len(batch) == 16384:
            check()
    if batch:
        check()
    report["queries_sha256"] = digest.hexdigest()
    print(label, report["cases"], "wrong", report["wrong"], flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exe", type=Path, default=Path("bin/garnet-linux-x86_64"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a fresh output path")
    exe = args.exe.resolve()
    fetch(args.cache, args.offline)
    groups = {}
    with tempfile.TemporaryDirectory(dir=args.cache) as work:
        src = Path(work) / "queries.txt"

        def test(label, cases):
            groups[label] = compare(exe, src, label, cases)

        for kind in DIM:
            fixture = fixtures(args.cache, kind)
            test("public_" + kind, fixture)
            test("scaled_" + kind, rescaled(kind, fixture))
            test("boundary_" + kind, boundary(kind))
            test("exponents_" + kind, binary64(kind))
        test("ulp_lattice", lattice())
        test("grid_exhaustive", grid())
        test("grid_near", near_grid())
        test("grid_outside", outside())
    wrong = sum(group["wrong"] for group in groups.values())
    total = sum(group["cases"] for group in groups.values())
    result = {
        "source": BASE,
        "sha256": DIGEST,
        "binary_sha256": sha(exe.read_bytes()),
        "script_sha256": sha(Path(__file__).read_bytes()),
        "total": total,
        "wrong": wrong,
        "groups": groups,
    }
    with args.output.open("x") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(total, "queries,", wrong, "wrong")
    return int(wrong != 0)


if __name__ == "__main__":
    raise SystemExit(main())
