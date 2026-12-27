# Native protocol entry point

The kernel identifies itself as Garnet 0.2.0. Garnet is the repository name. The native CLI speaks the [B-rep conformance protocol](https://github.com/springcraft-ai/brep-conformance/blob/de0905e7dd0e8b45256702013d571794457d4fcd/doc/api.md) on standard input and output.

~~~sh
bash tools/build-linux.sh
bin/garnet-linux-x86_64 --conformance
~~~

The registry can invoke the executable directly. No intermediary program selects a recipe, examines the suite, combines queries, modifies an input, or repairs an answer. See the [entry point](../src/main.blood), [line reader and dispatcher](../src/conformance/conformance.blood) and [native session examples](native-session.md). The dispatcher decodes a request into a session command, returns a handle or result, and maps errors to protocol categories. The native kernel selects internal representations and specialized construction paths. See [limits](operation-limits.md) for differences in modeling, measurement, export and further editing.

The unrelated BRep Bench command selects named implementations using a case ID. Its 289 workaround flags pertain only to that command. The conformance session receives no BRep Bench identifier or workaround list. No BRep Bench result enters the conformance report. The selected Springrep assertion port also runs separately.

The [clause counts](check-counts.json) include checks the suite did not run. See [reproduction commands](benchmarks.md#reproduce-the-measurements) for the exact suite pins and the distinction between the tagged suite and development snapshot. The [provenance notice](../NOTICE) covers upstream work.
