# Native STEP reader coverage

Of 4,532 distinct STEP files, **4,503 yielded an advanced B-rep topology report** and **220 became editable orthogonal solids** in Blood. The two counts answer different questions. The first checks incidence. Only the second reconstructs geometry, computes measures, writes a new STEP file and reads it back.

| Source | Files | Topology reports | Native solid transfers |
| --- | ---: | ---: | ---: |
| Springrep | 46 | 43 | 0 |
| brep-conformance | 18 | 14 | 0 |
| brep-bench | 4 | 4 | 0 |
| NIST PMI | 33 | 32 | 0 |
| CADFS, first 64 MiB of STEP archive | 4,431 | 4,410 | 220 |
| **Total** | **4,532** | **4,503** | **220** |

[Every input, digest, count, diagnostic and timing](readbench.csv) · [Independent checks of transferred solids](readbench.occt.csv)

## What changed

Nine NIST files originally failed on `VERTEX_LOOP`. The reader now checks that each point bound resolves to its own isolated vertex, counts it once and adds no fictitious edges. It also handles a connected, one-face shell bounded only by poles. The NIST topology count rose from 23 to 32. The remaining file, `nist_ftc_08_asme1_ap242-e1-tg.stp`, contains triangulated geometry without a supported solid root.

The inspection now traverses both `MANIFOLD_SOLID_BREP` and its `BREP_WITH_VOIDS` subtype. It follows the reversed inner shell references and rejects repeated shells within a solid. A transfer into the single-shell orthogonal kernel rejects point bounds, voided solids and accompanying open shells so that unsupported geometry cannot silently disappear through those paths.

## What the measurements establish

**Topology.** The CLI parses Part 21 references and checks face boundaries, edge adjacency, opposite uses, connected vertex fans and connected closed shells. Successful runs reported 8,055 solid definitions and 197,741 faces in total. A separate lexical count of explicit solid roots agreed in all successful files. Counts describe definitions rather than placed assembly instances. The largest file, CADFS `00560215`, has 5,043 faces. Twenty-six files lacked a supported solid root. Three Springrep fixtures failed opposite-edge checks.

A topology report says nothing about whether a curved face trims correctly, a void lies inside its outer shell or all assembly placements resolve. For example, `void-outside-its-shell.stp` has two internally connected shells, and `box-zero-length-edge.stp` has paired edge references. Both yielded topology reports. Both were refused by geometric transfer. Several fixtures deliberately encode problematic cases. These are coverage measurements on public inputs, independent of the upstream suites' scoring rules.

**Transfer.** Each file had a separate geometric import attempt, including files refused by inspection. All 220 accepted inputs produced native STEP files with identical summaries on native reread. The most frequent first refusals were coordinates off the micrometre grid (1,915), the one-shell constraint (765), cylindrical support surfaces (501), coordinates outside ±500 mm (335) and circular edges (289). A file may contain several unsupported features. The counts record the first reported obstacle only.

**Editing after transfer.** A separate build with the conformance protocol loaded each of the same 220 accepted sources through `read_step`, wrote each placed boundary with `write_step`, and read that result back. The session recomputes occupied cells so holes and steps survive future Booleans. In all 220 cases, both handles preserved area and volume within 1e-10 relative or 1e-8 absolute tolerance. Subtracting the reimported body from its source left zero volume in every case. [Session results](readbench.session.csv) cover those axis-aligned transfers only. Placed profiles whose edges leave the coordinate axes are refused. The direct CLI and session use different faceted STEP writer formats.

**Independent geometry checks.** Open CASCADE 8.0.1.1 read each accepted source and its replacement, 440 STEP reads in total. Every shape had one valid solid and one shell. For each pair, area and volume matched the native summary within relative tolerance 1e-7 or absolute tolerance 1e-6 in mm² or mm³. The largest source-to-result relative volume difference was 2.23e-15 rounded up. The largest relative area difference was 1.87e-14 rounded up.

The checker also rounded verified grid coordinates to integer micrometres, compared bounds, and classified the centers of the cells induced by the union of both sets of vertex coordinates. **All 8,589 inside/outside classifications agreed**, including empty cells. Midpoint comparisons exercise spatial material placement that mass properties alone can miss. Their coverage depends on the orthogonal, planar input restriction. The same 220 input and output pairs were byte-identical before and after the void-shell fix. The independent results were retained after comparing every pair and digest.

## Reproduce

Run from the Garnet root with Linux or WSL, Git and Python 3.10+. The optional verification can run separately in Windows Python on the same output directory. The commands fetch three public repositories, the NIST archive and the CADFS prefix. Start with a fresh results directory.

```sh
mkdir -p .blood/readbench
cd .blood/readbench
git clone https://github.com/springcraft-ai/springrep.git
git clone https://github.com/springcraft-ai/brep-conformance.git
git clone https://github.com/bmander/brep-bench.git
git -C brep-conformance checkout --detach de0905e7dd0e8b45256702013d571794457d4fcd
python3 brep-conformance/nist/fetch.py
cd ../..
python3 -B tools/readbench.py .blood/readbench/run \
  --repos .blood/readbench --cache .blood/readbench/cadfs-prefix.zip \
  --exe bin/garnet-linux-x86_64
python3 -B tools/readbench_session.py .blood/readbench/run
python3 -m pip install cadquery-ocp==8.0.1.1.0
python3 -B tools/readbench_verify.py .blood/readbench/run
```

[The native runner](../tools/readbench.py) reads repository file contents directly from pinned Git objects. It verifies the compressed prefix digest and individual member CRCs and checks a final SHA-256 manifest over ordered paths and input digests. It records each CLI attempt once with a 30-second timeout. No timeouts or unexpected process exits occurred. [The independent checker](../tools/readbench_verify.py) needs only the CSV and the accepted pairs retained by the runner.

The measured run used a Blood 0.0.24 Linux x86-64 build under WSL. The executable and temporary input files were in RAM. The median process wall times were 1.875 ms for inspection and 1.891 ms for attempted transfer, including refusals. Each number includes startup and file access. Other jobs ran on the same machine. Treat these single-run measurements as diagnostic data only.

| SHA-256 | Digest |
| --- | --- |
| Ordered corpus manifest | `c1abcbe4c503cab2221786c1e6380c98b7ec3cc532127a7e3a50e3c6ff5f615b` |
| Measured executable | `bde07bba22d3817e29f39865b03234185670031e9ec6827a4d4e134e842c6000` |
| Session executable | `8c4ef418906030429558fea4cc6a7d8f5564610e0b100086f771799b3bd7c6c9` |
| CADFS prefix | `0f976c535758394b278362c2cb677b459ab2b2b3d9d20ee913be500a26ac586a` |

## Sources and terms

The report distributes measurements only. All 403,415,138 input bytes were consumed without edits. The sample includes every tracked STEP fixture in the three pinned revisions and every complete STEP member in the named archive prefix. Archive order dominates the sample. It does not provide a population estimate or a comparison against another kernel.

- [Springrep](https://github.com/springcraft-ai/springrep/tree/b0c767c5e85cfd3091510fb0f6a57a26e2c81c8a) and [brep-conformance](https://github.com/springcraft-ai/brep-conformance/tree/de0905e7dd0e8b45256702013d571794457d4fcd), © 2026 Springcraft, Inc. MIT or Apache-2.0.
- [brep-bench](https://github.com/bmander/brep-bench/tree/b4b2c7ddeac51a93896a29ec6d9980aa25549e94), © 2026 the brep-bench contributors. MIT or Apache-2.0.
- The National Institute of Standards and Technology is the source of the [NIST PMI STEP test cases](https://www.nist.gov/document/nist-pmi-step-files). The [archive notice](https://github.com/springcraft-ai/brep-conformance/blob/de0905e7dd0e8b45256702013d571794457d4fcd/nist/NOTICE) records unrestricted use, attribution and warranty terms. No endorsement by NIST or MBx-IF is implied.
- [CADFS](https://huggingface.co/datasets/VladPyatov/CADFS/tree/dd76a9b891a6921815fd13c0452afb2d61e5f833) by Vladislav Pyatov, Gleb Bobrovskikh, Saveliy Galochkin, Nikita Boldyrev, Oleg Voynov, Alexander Filippov, Gonzalo Ferrer, Peter Wonka and Evgeny Burnaev, [CVPR 2026](https://arxiv.org/abs/2605.01925). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
