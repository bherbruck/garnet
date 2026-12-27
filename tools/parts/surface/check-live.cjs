// node check-live.cjs path/to/view.wasm path/to/library.json [divisions or auto]
const {readFileSync} = require("node:fs");
const {inflateSync} = require("node:zlib");
const [binary, library, resolution] = process.argv.slice(2);
const density = require("./density.js");
const divisions = !resolution || resolution==="auto" ? "auto" : Number(resolution);
const wasm = new WebAssembly.Module(readFileSync(binary));
const w = new WebAssembly.Instance(wasm, {env: {angleOf: Math.atan2}}).exports;
const entries = JSON.parse(readFileSync(library));
const families = new Set();

function setup(entry) {
    const {mesh} = JSON.parse(inflateSync(Buffer.from(entry.payload, "base64")));
    const data = Buffer.from(mesh.surface.data, "base64");
    new Uint8Array(w.memory.buffer, w.input(), data.length).set(data);
    if (!w.setup(mesh.surface.count, data.length / 4)) throw Error("setup failed");
    return [...mesh.lo, ...mesh.hi];
}

function run(bounds, tile, count, compare) {
    w.partition(tile, count);
    const n = w.mesh(...bounds, divisions==="auto"?density(bounds.slice(0,3),bounds.slice(3)):divisions);
    const m = w.vertexCount();
    if (n < 0 || n % 3 || !n && count === 1) throw Error("invalid count " + n);
    const v = new Float32Array(w.memory.buffer, w.vertices(), m * 6);
    const t = new Uint32Array(w.memory.buffer, w.indices(), n);
    for (let j = 0; j < v.length; j += 6) {
        const norm2 = v[j+3]**2 + v[j+4]**2 + v[j+5]**2;
        if (!Number.isFinite(v[j]+v[j+1]+v[j+2]) || !(Math.abs(norm2-1) < 1e-4))
            throw Error("invalid vertex " + j/6);
    }
    for (let j = 0; j < n; ++j) {
        if (t[j] >= m) throw Error("invalid index " + j);
    }
    if (compare) {
        // Exact oriented triangle multiset. Compare all 18 float32 values
        // including normals, independent of worker-local vertex numbering.
        const raw = Buffer.from(v.buffer, v.byteOffset, v.byteLength);
        const face = Buffer.allocUnsafe(72);
        for (let j = 0; j < n; j += 3) {
            for (let k = 0; k < 3; ++k) {
                const p = t[j+k]*24;
                raw.copy(face, 24*k, p, p+24);
            }
            const key = face.toString("latin1");
            const next = (compare.get(key) || 0) + (count === 1 ? 1 : -1);
            if (!next) compare.delete(key);
            else compare.set(key, next);
        }
    }
    return n/3;
}

let failed = 0, tested = 0, matched = 0, total = 0, min = Infinity, max = 0;
for (let i = 0; i < entries.length; ++i) {
    const entry = entries[i];
    try {
        const bounds = setup(entry);
        const compare = families.has(entry.family) ? null : new Map();
        const size = run(bounds, 0, 1, compare);
        tested++;
        min = Math.min(min, size);
        max = Math.max(max, size);
        total += size;
        if (compare) {
            families.add(entry.family);
            for (let k = 0; k < 8; ++k) run(bounds, k, 8, compare);
            if (compare.size) throw Error(compare.size + " unmatched triangle records");
            matched++;
        }
    } catch (error) {
        console.error("FAIL", i, entry.name, String(error));
        failed++;
    }
    if ((i+1)%100 === 0) console.log("Processed", i+1, "of", entries.length);
}
console.log({divisions, tested, total, min, max, matched, failed});
process.exitCode = failed ? 1 : 0;
