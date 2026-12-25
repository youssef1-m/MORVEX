![MORVEX](assets/morvex-header-dark-1200x200.png)

# MORVEX

**Turn one photo into a 3D model on your own computer, offline, no account, no upload.**

MORVEX takes a single picture of an object, cuts it out, reconstructs it in 3D, colours it from the photo, and writes a `.glb`, `.obj` and print-ready `.stl`. Everything runs on the CPU. Nothing leaves the machine.

![Chair result](assets/screenshot-chair.png)

*Four views of an actual MORVEX result, rendered from the exported file. This is the chair example below: shape IoU 0.964, colour error 0.128.*

## What it does

- **Cutout and subject box.** Full U2Net removes the background. You can also drag a box around the object yourself, which is the reliable way to tell it *which* object you mean.
- **Reconstruction.** TripoSR (MIT) turns the single view into a triplane field, meshed with marching cubes evaluated in slabs so it fits in 2 GB of RAM.
- **Colour that survives.** The model's own vertex colour is refined by projecting the photo onto the camera-facing surface, then baked into a real UV texture map inside the GLB. Not vertex colour only.
- **Print output.** A watertight-ish mesh exported as STL at a chosen longest dimension (100 mm by default).
- **Scores, not claims.** Every run renders the result from the input viewpoint and reports silhouette IoU and colour RMSE against the prepared photo.

![Teapot result](assets/screenshot-teapot.png)

*Teapot: shape IoU 0.972, colour error 0.077.*

## What it cannot do (read before you judge it)

One photo on a CPU cannot reproduce an object exactly. That is the method's ceiling, not a setting.

- **More resolution is not more detail.** The same chair at 160 resolution scored 0.852 and at 256 scored 0.845 with 2.6x the triangles. Higher settings give a smoother surface, not new information.
- Faces, hair, joints, straps, text and engraving are not recovered. A figurine comes out as its silhouette with rough colour.
- Glossy, transparent or very thin parts fail.
- The unseen side is invented. The back of a model is a guess.
- Automatic cropping picks the biggest object. On a cluttered desk that is often the monitor, not the thing you wanted. Draw a box.
- Meshes usually close, but expect to repair in a slicer before printing.

![Astronaut with a drawn box](assets/screenshot-astronaut.png)

*Astronaut figurine on a cluttered desk, with a box drawn around him: shape IoU 0.852, colour error 0.0425. Without the box the same pipeline modelled the keyboard behind him.*

## Results on the fixed test set

All numbers measured on one CPU core with 2 GB of RAM. Shape IoU and colour RMSE are aligned
(both sides cropped to their subject) so framing cannot flatter a result; higher IoU is better,
lower RMSE is better.

| test | engine | faces | shape IoU | colour RMSE | time |
| --- | --- | --- | --- | --- | --- |
| chair, automatic crop | TripoSR 256 | 88,728 | 0.961 | 0.152 | 40 s |
| chair, drawn box + texture | TripoSR 256 | 102,752 | 0.964 | 0.128 | 41 s |
| teapot, automatic crop | TripoSR 256 | 101,696 | 0.956 | 0.071 | 41 s |
| teapot, drawn box + texture | TripoSR 256 | 88,808 | 0.972 | 0.077 | 44 s |
| astronaut on a desk, automatic crop | TripoSR 256 | 96,424 | 0.984 * | 0.226 | 45 s |
| astronaut on a desk, drawn box + texture | TripoSR 256 | 105,396 | 0.852 | 0.0425 | 45 s |
| messy desk, automatic crop | TripoSR 256 | 104,188 | 0.568 * | 0.133 | 46 s |
| Monstree, 41 photos, poses only | pycolmap SfM | - | - | - | 91 s (20.5 + 49.1 + 21.0) |
| Monstree, sparse fallback | SfM points -> Poisson | 8,291 | n/a | n/a | +0.7 s |
| Monstree, dense | OpenMVS | not run yet | - | - | - |

\* Those two rows scored against a whole-scene mask, so the number flatters them: the model
that came out was the keyboard and the desk, not the subject. The pictures show the truth and
the drawn-box row is the one that counts.

The Monstree rows use the public AliceVision `dataset_monstree` set (41 photos of a small toy,
resized to 800 px). SfM succeeded and produced 1,114 measured 3D points; the sparse Poisson
surface over those points is a coarse floor, not photogrammetry quality. The dense OpenMVS row
is deliberately empty: that stage has never executed anywhere, because the Linux build needs
GLIBC 2.38 and a Windows build cannot run on Linux. When it runs, its number goes in that row.

## Quickstart

### Windows 64-bit (the intended way)

Download the zip from the latest release: **[Releases](https://github.com/youssef1-m/MORVEX/releases/latest)** - file `MORVEX_portable_win64.zip`, 1.08 GB.

1. Unzip the whole `MORVEX` folder (about 1.69 GB unzipped). Do not install anything; there is no installer and no admin rights needed.
2. Double-click `MORVEX.bat`.
3. Choose a photo, drag a box around the object, press **Convert**.
4. Results land in `output\<photo name>\`: `.glb`, `.obj`, `.stl`, plus a preview.

The folder ships with its own Python and the model weights inside it (968 MB in `weights/`), so it works with no internet at all. Windows will warn about an unknown publisher because the app is not code-signed: "More info" then "Run anyway".

### Windows 32-bit

Not supported, and not because of packaging: PyTorch has no 32-bit Windows builds, onnxruntime has none either, and a 32-bit process cannot address enough memory for the model. A 32-bit folder would fail on first launch, so it is not shipped.

### Mac

The code is portable; a Mac build is a packaging step (same packer, Apple wheels), not a rewrite. No Mac build is published yet.

### From source (any OS)

```
python -m venv venv && venv/bin/pip install -r requirements.txt
python download_weights.py weights
python convert_weights.py weights
python gui.py
```

CLI:

```
python worker.py photo.jpg out_dir --mc 256 --texture 1024 --weights weights/model_bf16.ckpt --crop-box 0.37,0.31,0.61,0.75
```

`--crop-box` is `x0,y0,x1,y1` as fractions of the image. Omit it to let the automatic cutout decide.

## The .exe question, honestly

- **Now:** a portable folder you unzip and run. No installer, no admin, no Python on the machine, weights included.
- **A single .exe:** `build_exe.bat` builds one with PyInstaller on any Windows machine, no admin needed if it writes into your user folder. It cannot be produced on a Linux build machine, which is why it is a script and not a shipped file yet.

## Several photos of one object (multi-photo mode)

```
python worker.py photo1.jpg,photo2.jpg,photo3.jpg out_dir --multiview
```

This is a different engine from the single-photo path, and it is chosen by how many photos you give it.

- **What it is:** real photogrammetry. pycolmap (COLMAP) recovers camera poses and a sparse point cloud; OpenMVS then does the dense reconstruction (`DensifyPointCloud`, `ReconstructMesh`, `TextureMesh`). If OpenMVS is missing or fails, the app falls back to a Poisson surface over the measured sparse points and says so in the output - it never silently pretends the coarse result is dense.
- **What it needs:** 20-30 overlapping photos walking around the object, even light, no motion blur, no mirror or transparent surfaces. With 3-4 photos it will not fuse, and the app says so instead of returning a blob.
- **What it costs:** minutes, not seconds - SfM plus PatchMatch on a laptop CPU.
- **In the portable build:** the release folder carries the OpenMVS binaries in `openmvs/` and pycolmap plus Open3D inside the bundled Python, so multi-photo works with nothing to install and no internet.
- **Licence note:** OpenMVS is AGPL-3.0 and is run as a separate program. See THIRD_PARTY.md before redistributing.
- **What it is not:** it is not a learned multi-view model. Checkpoints like Hunyuan3D-2mv, Pixal3D or TripoSG fuse views properly, but they are GPU-class and will not run on a school laptop. Shipping a heuristic and calling it inference would be dishonest, so the honest split is: one photo -> TripoSR (guesses the back), many photos -> photogrammetry (measures it).

## Fully local, free, no account

MORVEX runs entirely on your own computer. There is no API, no account, no key, no sign-up and
nothing to pay. It works with the internet switched off, and your photos never leave the
machine. The models it uses are already inside this folder.

## The files it writes

One mesh, every format, chosen in the window or with `--formats stl,glb,blend`:

| Format | Keeps colour | What it is for |
| --- | --- | --- |
| STL (binary) | no, geometry only | printing. Scaled so the longest side is the size you ask for (100 mm by default) |
| GLB | yes, baked texture | the one to look at, and the one that opens in Blender, Windows 3D Viewer and most viewers |
| OBJ + MTL + PNG | yes, texture and material files beside it | older tools and slicers that want OBJ |
| PLY | yes, vertex colours | scanning and research tools |
| 3MF | yes | modern slicers (PrusaSlicer, Bambu Studio, Cura) |
| FBX | yes, with the texture attached | game engines and DCC tools |
| .blend | yes, material wired to the texture | a real Blender scene with the object named, written by Blender itself through the bundled bpy module, so you can open it and edit it |

STL is the only geometry-only format: it carries no colour by design, not because the colour was
lost. The result line and a note beside the files say which formats were written, which were
skipped and why.

The .blend and .fbx writers use Blender as a Python module (bpy 4.2 LTS), which is inside this
folder. That costs about 615 MB of the folder size and is why the portable zip is 1.6 GB instead
of 1.3 GB. If bpy ever fails to import on a machine, those two formats are skipped with a plain
message and everything else still works.

## Symmetry prior (one photo, symmetric objects)

`--symmetry auto|on|off` (default `auto`). When the photo's silhouette is left-right symmetric enough (score >= 0.90), the visible half is mirrored across the view plane and welded with a smoothed seam, instead of trusting the network's invented back. On an asymmetric object (a teapot with a side handle) the gate keeps it off. This is a prior, not inference: it assumes the object is symmetric, which is right for figurines and wrong for most real things.

Current state, honestly: the mirrored result still has a flat back, because slicing the visible half leaves a cap plane that mirroring turns into a wall. It is behind a flag and off by default for photos that are not clearly symmetric (score below 0.90). Treat it as experimental.

## Requirements

- 64-bit Windows (or Linux/macOS from source), 2 GB RAM minimum, 4 GB comfortable.
- About 2.5 GB of disk with the weights.
- No GPU. Measured on 1 CPU core: reconstruction about 20 s, a 256-resolution mesh about 25 s, whole job about 45 s.

## Architecture

![Pipeline](assets/pipeline.svg)

```
cutout.py    background removal (U2Net ONNX) + embedded-alpha and drawn-box handling
pipeline.py  orchestration: prepare -> reconstruct -> mesh -> colour -> texture -> export
render.py    small numpy rasterizer used for previews and for scoring
texture.py   cylindrical UV unwrap with seam splitting + texture bake
metrics.py   silhouette IoU and colour RMSE, aligned so framing cannot skew them
worker.py    one photo in, files out, one JSON result line
stage.py     the same pipeline split into stages for low-memory machines
gui.py       Tk window: pick photo, draw box, convert, open output folder
```

Design notes worth knowing if you touch the code:

- The checkpoint is memory-mapped and assigned into a meta-device skeleton, so a 1.7 GB file never exists twice in RAM. bf16 weights cut it to 838 MB; CPU bf16 is roughly 30x faster than fp16 here.
- The decoder runs in fp32 because `grid_sample` has no bf16 CPU kernel.
- `torchmcubes_shim.py` replaces torchmcubes (no PyPI wheel) with scikit-image. Its axis order matters: get it wrong and every mesh comes out transposed.
- xatlas is optional and off by default; it segfaults on some CPU builds.

## Troubleshooting

- **"weights missing"** - the app refuses to download silently. Put `model_bf16.ckpt`, `u2net.onnx`, `config.yaml` and `dino/config.json` in the `weights` folder next to the app.
- **The model looks like the wrong object** - draw the box. Automatic cropping picks the largest thing in frame.
- **It came out blobby** - the photo is too detailed, too glossy, or the object is too small in frame. Move closer, fill the frame, use matte subjects.
- **Out of memory** - use `--mc 160` and close other programs. The stage runner (`stage.py recon` then `stage.py mesh`) keeps peak memory lower.
- **Crash inside the texture step** - pass `--texture 0` for vertex colour only.

## Licence

MIT. See [LICENSE](LICENSE). Bundled third-party components keep their own licences: TripoSR (MIT), U2Net/Silueta (MIT), PyTorch (BSD-3-Clause), onnxruntime, trimesh, numpy, Pillow.

The model weights are not in this repository (2 GB of binaries); they are included in the portable release folder.
