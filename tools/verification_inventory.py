#!/usr/bin/env python3
"""List Garnet's sibling tests and finite model checks without running them."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

# Mask examples and literals before counting syntax. Preserve offsets and newlines.
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|r(#+)".*?"\1|'
                   r'\btest\s+"(?P<name>(?:\\.|[^"\\])*)"|"(?:\\.|[^"\\])*"', re.S)
SPEC = re.compile(r'\bverify\s*\.\s*spec\s*(?=<|\()')
MODEL = re.compile(r'\bverify\s*\.\s*spec\s*[<(]\s*([\w.]+)')
METRICS = {
    "spec_calls": SPEC,
    "explorations": re.compile(r'\.\s*try_explore\s*\('),
    "proved": re.compile(r'\.\s*assert_proved\s*\('),
    "ok": re.compile(r'\.\s*assert_ok\s*\('),
    "violated": re.compile(r'\.\s*assert_violated\s*\('),
}
COLUMNS = ("sources", "test_files", "tests", *METRICS, "model_tests")
LIMITS = ("Counts describe source sites in sibling *_tests.blood files. A model test contains "
          "both verify.spec and assert_proved directly in its body. Helper calls are not traced. "
          "Only an executed test can confirm a verdict. A finite model covers its encoded "
          "states, transitions and properties. Other geometry in the folder remains unassessed.")


def scan(path, counts):
    names = {}
    def mask(match):
        if match["name"] is not None:
            names[match.start()] = match["name"]
        return re.sub(r"[^\n]", " ", match.group())

    code = TOKEN.sub(mask, path.read_text(encoding="utf-8-sig"))
    counts["tests"] += len(names)
    for key, regex in METRICS.items():
        counts[key] += len(regex.findall(code))
    for start, name in names.items():
        left = code.index("{", start)
        depth = 0
        for mark in re.finditer("[{}]", code[left:]):
            depth += 1 if mark.group() == "{" else -1
            if depth == 0:
                body = code[left:left + mark.end()]
                break
        else:
            raise ValueError(f"Unclosed test in {path.name} on line {code.count(chr(10), 0, start)+1}")
        metrics = {k: len(rx.findall(body)) for k, rx in METRICS.items()}
        if any(metrics.values()):
            proof = bool(metrics["spec_calls"] and metrics["proved"])
            counts["model_tests"] += int(proof)
            yield dict(name=name, file=path.name, line=1 + code.count("\n", 0, start),
                       models=MODEL.findall(body), model_test=proof, **metrics)


def inventory(root):
    src = root / "src"
    if not src.is_dir():
        raise ValueError("Select a Garnet checkout containing src")
    local, groups, total = defaultdict(Counter), defaultdict(Counter), Counter()
    checks = []
    for path in sorted(src.rglob("*.blood")):
        directory = path.parent.relative_to(root).as_posix()
        row = local[directory]
        if path.name.endswith("_tests.blood"):
            row["test_files"] += 1
            checks.extend(dict(directory=directory, **item) for item in scan(path, row))
        else:
            row["sources"] += 1
    for directory, row in local.items():
        groups["/".join(directory.split("/")[:2])].update(row)
        total.update(row)
    def rows(table):
        return {name: {k: row[k] for k in COLUMNS} for name, row in sorted(table.items())}
    return dict(scope=LIMITS, totals={k: total[k] for k in COLUMNS}, subsystems=rows(groups),
                directories=rows(local), checks=checks,
                unmodeled_subsystems=sorted(k for k in groups if not groups[k]["model_tests"]),
                unmodeled_directories=sorted(k for k in local if not local[k]["model_tests"]))


def markdown(data):
    lines = ["# Garnet verification inventory", "", LIMITS, "",
             "The src row holds entry files. Nested directories roll up to the parent subsystem.", "",
             "| Subsystem | Sources | Test files | Tests | Spec calls | Explorations | Proved | OK | Violated | Model tests |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, vals in [*data["subsystems"].items(), ("Total", data["totals"])]:
        lines.append("| " + name + " | " + " | ".join(str(vals[k]) for k in COLUMNS) + " |")
    lines.extend(["", "## Model proof tests", ""])
    for test in data["checks"]:
        if test["model_test"]:
            loc = "{directory}/{file}#L{line}".format(**test)
            lines.append(f"- {test['name']} ({', '.join(test['models'])}) in \x60{loc}\x60")
    if not data["totals"]["model_tests"]:
        lines.append("None detected.")
    controls = [test for test in data["checks"] if test["violated"]]
    if controls:
        lines.extend(["", "## Expected violations", ""])
        lines.extend("- {name} in {directory}/{file}#L{line}".format(**test) for test in controls)
    lines.extend(["", "## Directories with no direct model proof test", ""])
    lines.extend("- " + name for name in data["unmodeled_directories"])
    if not data["unmodeled_directories"]:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    cli.add_argument("--json", action="store_true", help="Include nested counts and verdict sites")
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    data = inventory(args.root)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n" if args.json else markdown(data)
    if args.out:
        args.out.write_text(text, encoding="utf8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
