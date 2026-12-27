# Inspecting a solid

[Open the gallery](http://127.0.0.1:8743/gallery) · [Pipe cross](http://127.0.0.1:8743/gallery#nurbs/oblique-hollow-pipe-cross) · [Tight helix](http://127.0.0.1:8743/gallery#swept/ball-screwed-round-a-tight-helix) · [G2 setback history](http://127.0.0.1:8743/bench#history/fillet-setbacks-g2-bd7db2dbdc2509b0/002-fillet_setback_g2)

The source release ships with a small starter gallery. For a full local catalog, build the kernel using the [build guide](../README.md#build), then run the following commands once in a fresh checkout. The meshing and thumbnail tools require NumPy, cadquery-ocp, Pillow, ModernGL and OpenGL 3.3 or EGL. The generated cache can use several GB.

~~~sh
git clone https://github.com/bmander/brep-bench.git ../brep-bench
git -C ../brep-bench checkout b4b2c7ddeac51a93896a29ec6d9980aa25549e94
python3 tools/cache_models.py export gallery --upstream ../brep-bench
python3 tools/cache_models.py mesh gallery
python3 tools/preview_thumbs.py gallery
python3 -B tools/live.py --port 8743
~~~

The server can use an alternate cache via GARNET_GALLERY or GARNET_HISTORY_CACHE.

![The oblique hollow pipe cross rendered from STEP](pipe-cross.png)

## Display geometry

The gallery lists the 688 graded BRep Bench passes. The [source manifest](gallery-sources.json) compares the stored downloads with a fresh export from the released executable, with the four ASCII meshes repacked into binary STL. Of these, 684 have STEP exports. Four are STL only. Some STEP files contain faceted geometry. An alternate construction is flagged where reported by the harness. The status is a benchmark grade, which does not certify that every visible feature is correct.

The STEP route uses OCCT BRepMesh to tessellate trimmed faces, preserves seams with distinct face normals, and sends indexed glTF 2.0 binary meshes to WebGL. OCCT serves only as a reader, validator and display tessellator in this path. The model and grade are produced separately. Curved surfaces have finite display resolution. The requested chord tolerance scales with the bounding-box diagonal and has a small absolute floor.

In shaded mode the browser first uses interpolated curvature to refine the visible portion during navigation. Coincident face boundaries share split decisions. After a short pause, the local server requests a view-specific mesh from the original STEP surfaces. The **STEP · Surface** badge identifies this pass. It uses shared trim curves, surface normals and camera-relative coordinates. Subdivision targets sampled deviations below 0.20 CSS pixels. The [display audit](display-audit.json) records eight pipe and drum views, with a worst sampled deviation below 0.118 pixels. Run `python tools/verify_display.py` against the local server with NumPy installed.

The zoom limit is 65,536×. Sampling does not bound all points on arbitrary splines. Large or unsupported inputs and views that exceed the time or triangle budget keep the preview. The first STEP close-up on a complex model can take several seconds to prepare. STL uses angle-weighted normals across shallow edges. Its silhouette remains fixed. Facets and Wireframe intentionally show the base mesh. Downloads always contain the full model.

The 20 equal-radius three-edge G2 box setback histories have a separate ray renderer. It uses the [corner field](g2-convexity.md) after checking the native mesh vertices against it. Other histories retain fixed previews. Selecting the later probe box leaves the original fillet in its own branch.

The gallery shows **Alternate construction** on 285 models. Expand it for the declared method and source location. The benchmark marker is self-reported. It records a choice in an individual recipe and does not grade accuracy. Use `python tools/gallery_catalog.py` to rebuild this index.

The precomputed set has 673 standard GLBs. Eleven large STEP models and four STL-only models use the STL preview. The structural checks found thin triangles with facet normals opposing the local surface normal on 54 other models, at most 0.0382% of a model's area. Neither the pipe nor the helix showed that issue. This remains a possible source of isolated shading artifacts.

The [pipe audit](verify-pipe.json) compares one independently read solid against the two communicating bores, with 482 axial samples and 3,000 other points. Reproduce it with `python tools/verify_pipe.py gallery/nurbs/oblique-hollow-pipe-cross.step`. The intentional overlap in the tight helix and the sharp pipe junction are features of the source models.

## Regenerating data

Use a fresh output directory for exports. Use Linux or WSL for commands that run the native executable. Mesh and thumbnail tools need the packages listed in their module descriptions.

```sh
chmod +x bin/garnet-linux-x86_64
python3 tools/cache_models.py export gallery --upstream /path/to/brep-bench
python3 tools/cache_models.py mesh gallery
python3 tools/preview_thumbs.py gallery
python3 tools/cache_glb.py gallery
python3 tools/cache_history.py docs/histories.jsonl.gz previews --include-g2
python3 tools/verify_corner.py --cache previews
```

For an individual detail level use `python tools/tessellate.py gallery/nurbs/oblique-hollow-pipe-cross.step --lod fine -o gallery/nurbs/oblique-hollow-pipe-cross.fine.glb`. Repeat with ultra in both places for closer zoom. Additional fixed preview coverage is available through the [blend display helper](../tools/g2-display/README.md). The [feature history guide](feature-history.md) explains editing and replay. A box after the primary fillet in a setback test is a separate probe body. Selecting it does not replace the filleted solid.

