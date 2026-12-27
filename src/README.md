# Source guide

[The package manifest](../package.blood) declares one Blood package named garnet. The public CLI starts at [main.blood](main.blood). The layout groups files by purpose while their namespace declarations set symbol scope. Internal folders share the parent namespace unless the source declares a subnamespace.

| Task | Start here |
| --- | --- |
| Understand persistent handles and native operations | [conformance](conformance/conformance.blood), [session](session/) |
| Construct a profile or a loft | [profiles](profiles/), [loft](loft/), [spline](spline/) |
| Follow a Boolean or a blend | [pair](pair/), [operations](operations/), [fullblend](fullblend/), [edge](edge/) |
| Trace a sweep or a turned part | [swept](swept/), [revolution](revolution/), [machining](machining/) |
| Inspect tessellation or the implicit evaluator | [mesh](mesh/), [field](field/) |
| Follow STEP import and export | [exchange](exchange/), [imported](imported/) |
| Review benchmark recipes | [bench](bench/bench.blood), [dispatch](dispatch/), [flags](../benchmarks/workarounds.toml) |

## Conventions

Keep related files together. Use a child package only for a real capability, FFI or dependency boundary. Give exports and exported fields an explicit `pub` and use `priv` for internals. Private free functions can serve sibling files in the same package and namespace. A private method is local to its file.

Put tests in a sibling `*_tests.blood` file. Blood 0.0.24 puts these files into the test batch automatically when the package has no custom batches. Run `blood check` and `blood test --release` from the repository root.
