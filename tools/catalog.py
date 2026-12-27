"""Replay independently recorded modeling sequences, without measured benchmark results."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from feature_tree import Kernel, execute, ModelError, DEFAULT

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trace",type=Path)
    cli.add_argument("results",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--binary",type=Path,default=DEFAULT)
    cli.add_argument("--constructive",action="store_true")
    args=cli.parse_args()
    rows=json.loads(args.results.read_text(encoding="utf8"))["cases"]
    counts=Counter()
    examples=[]
    longest=[]
    with Kernel(args.binary) as k, args.trace.open(encoding="utf8") as raw, gzip.open(args.output,"wt",encoding="utf8") as out, \
         gzip.open(str(args.output)+".timeline.gz","wt",encoding="utf8") as measures:
        for record,case in zip(map(json.loads,raw),rows,strict=True):
            # Preserve provenance. A case can contain several construction
            # branches. Passing queries are not feature operations.
            if case["outcome"]!="pass" or case.get("kind")=="rejection":
                counts["outside_positive_passes"]+=1
                continue
            if record["external_input"] or not record["nodes"]:
                counts["external_or_no_history"]+=1
                continue
            nodes=record["nodes"]
            doc={"case":case["id"],"family":case["family"],"nodes":nodes}
            if args.constructive:
                doc["constructive"]=True
            try:
                timeline=execute(k,doc)
            except ModelError as e:
                counts["replay_error"]+=1
                if len(examples)<8:
                    examples.append([case["id"],str(e)[:150]])
                continue
            # Browser data are kept separate from the editable document.
            # They come from the second modeling run, never a benchmark oracle.
            measures.write(json.dumps([case["id"],timeline],separators=(",",":"))+"\n")
            longest.append((len(nodes),case["id"]))
            counts["rebuilt"]+=1
            counts["features"]+=len(nodes)
            if len(nodes)>1:
                counts["multi_feature"]+=1
            out.write(json.dumps(doc,separators=(",",":"))+"\n")
    print(json.dumps(dict(counts=counts,errors=examples,longest=sorted(longest,reverse=True)[:5]),indent=2))
if __name__=="__main__":
    main()
