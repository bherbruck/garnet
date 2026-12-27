"""Build a self-contained case browser from the graded public reports."""
from pathlib import Path
import json
import base64


docs = Path(__file__).resolve().parents[1] / "docs"
def load(name):
    return json.loads((docs/name).read_text(encoding="utf-8"))

def compact(row):
    step = row.get("step")
    verdict = step.get("form") if isinstance(step,dict) else step or row.get("step_verdict")
    return [row["outcome"],row.get("why",""),row.get("volume"),row.get("area"),
            verdict if row.get("measured")=="step" else row.get("measured")]

def generate():
    native = load("native-cases.json")["cases"]
    ref = {r["case"]:r for r in load("companion-bench.json")["cases"]}
    summary = load("native-summary.json")
    assert set(ref)=={r["case"] for r in native}
    rows = []
    for a in native:
        key=a["case"]
        b=ref[key]
        probes = {r["name"]:r for r in b.get("probes",[])}
        assert set(probes)=={r["name"] for r in a.get("probes",[])}
        def row(left,right,name):
            rows.append([key,name,compact(left),compact(right),key in summary["workarounds"],b["settled"]])
        row(a,b,"")
        for probe in a.get("probes",[]):
            row(probe,probes[probe["name"]],probe["name"])
    data = json.dumps(rows,separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")
    source=(Path(__file__).with_name("scoreboard.template.html")).read_text(encoding="utf8")
    if (docs/"timelines.jsonl.gz").is_file():
        def compressed(name):
            binary=(docs/name).read_bytes()
            return base64.b64encode(binary).decode("ascii")
        panel=Path(__file__).with_name("history-panel.html").read_text(encoding="utf-8-sig")
        panel=panel.replace("__PROGRAMS__",compressed("histories.jsonl.gz")).replace("__MEASURES__",compressed("timelines.jsonl.gz"))
        views=docs/"housing-previews.jsonl.gz"
        panel=panel.replace("__HOUSINGS__",compressed(views.name) if views.is_file() else "")
        example=docs.parent/"examples"
        model=json.loads((example/"feature-tree.json").read_text(encoding="utf-8-sig"))
        rows=json.loads((example/"feature-steps/timeline.json").read_text(encoding="utf-8-sig"))
        rail=json.loads((example/"rounded-s-history.json").read_text(encoding="utf8"))
        timeline=json.loads((example/"rounded-s-timeline.json").read_text(encoding="utf8"))
        panel=panel.replace("__DEMO__",json.dumps([model,rows["features"],rail,timeline]).replace("<","\\u003c"))
        source=source.replace('<nav>','<nav><a href="/gallery">Model gallery</a><a href="#history">Feature histories</a>').replace("</body>",panel+"</body>")
    (docs/"scoreboard.html").write_text(source.replace("__ROWS__",data),encoding="utf8")

if __name__=="__main__":
    generate()

