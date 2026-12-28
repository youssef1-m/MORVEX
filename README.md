![MORVEX](assets/morvex-header-dark-1200x200.png)

# MORVEX

**One photo in, a 3D model out. On your own computer, offline, free, no account, no GPU.**

MORVEX takes a single picture of an object, cuts it out, reconstructs it in 3D, colours it from the
photo, and writes `.stl`, `.glb`, `.obj`, `.ply`, `.3mf`, `.fbx` and a real `.blend`. Everything
runs on the CPU. Nothing leaves the machine, and it works with the network unplugged.

![Chair turntable](assets/chair-turntable.gif)

*A chair this app built from one photo, rendered from the exported `.glb` and turned through 360
degrees. Same mesh you would open in Blender.*

| | |
| --- | --- |
| **Input** | one photo of one object |
| **Output** | STL, GLB, OBJ, PLY, 3MF, FBX, `.blend` |
| **Hardware** | any 64-bit Windows machine, CPU only, no GPU, no CUDA |
| **Network** | none, ever: weights are inside the folder |
| **Price** | free, MIT licence |
| **Measured** | shape IoU and colour error printed by the app on every run |

## See it work

### One photo, nothing drawn by hand

![Chair, step by step](assets/chair-compare.png)

The photo goes in. U2Net cuts the object out. The model sees the cut-out on a neutral background.
The last row is the exported mesh, rendered from four sides. The back of the chair is invented:
the photo never showed it. That is the honest limit of every single-view method, including this
one, and you can see it in the side view.

Measured on this run: 87,780 faces, watertight, shape IoU 0.770 framed / 0.956 aligned, colour
error 0.086 framed / 0.141 aligned. Both numbers are explained under [Results](#results-on-the-fixed-test-set).

### The hard case: when the object is not the biggest thing in the frame

![Astronaut in front of a wall](assets/astro-compare.png)

This photo has a small astronaut standing in front of a wall of bricks. The app keeps the largest
object, which here is the wall, so the wall is what it built. The numbers are high (0.877 framed /
0.983 aligned) because both sides of the comparison agree on the wall: a good score is not the
same thing as the right object. Draw a box around the astronaut and the same pipeline builds the
astronaut instead. This is why the window asks you to draw a box, and why the crop box exists in
the CLI.


## What it does

- **Cutout and subject box.** Full U2Net removes the background, and since 2.6.0 the mask is cut down to the main object, so clutter around it is not rebuilt. Drag a box when the object you want is not the biggest thing in the photo.
- **Reconstruction.** TripoSR (MIT) turns the single view into a triplane field, meshed with marching cubes evaluated in slabs so it fits in 2 GB of RAM.
- **Colour that survives.** The model's own vertex colour is refined by projecting the photo onto the camera-facing surface, then baked into a real UV texture map inside the GLB. Not vertex colour only.
- **Print output.** A watertight-ish mesh exported as STL at a chosen longest dimension (100 mm by default).
- **Scores, not claims.** Every run renders the result from the input viewpoint and reports silhouette IoU and colour RMSE against the prepared photo.

![Teapot result](assets/screenshot-teapot.png)

*Teapot: shape IoU 0.973 aligned / 0.591 framed, colour error 0.126 aligned / 0.024 framed.*


## What it cannot do (read before you judge it)

One photo on a CPU cannot reproduce an object exactly. That is the method's ceiling, not a setting.

- **More resolution is not more detail.** On the same photo, the Fast preset scored 0.880 shape IoU / 0.046 colour error and the High preset scored 0.878 / 0.041 with 2.3x the triangles. Texture 1024 versus 2048 changed nothing at all (0.8797 / 0.0463 both times). Higher settings give a smoother surface, not new information.
- Faces, hair, joints, straps, text and engraving are not recovered. A figurine comes out as its silhouette with rough colour.
- Glossy, transparent or very thin parts fail.
- The unseen side is invented. The back of a model is a guess.
- The mask keeps the biggest object and drops the rest. If the thing you want is not the biggest, draw a box around it, or pass `--no-isolate` to keep everything in the frame.
- Meshes usually close, but expect to repair in a slicer before printing.



## Results on the fixed test set

Higher shape IoU is better, lower colour RMSE is better. Both are computed by the app on every
run, so any photo you put through it gets the same two numbers.

| photo, automatic crop | engine | faces | shape IoU framed | shape IoU aligned | colour RMSE framed | colour RMSE aligned |
| --- | --- | --- | --- | --- | --- | --- |
| chair | TripoSR 256 | 87,780 | 0.770 | 0.956 | 0.086 | 0.141 |
| teapot | TripoSR 256 | 89,164 | 0.591 | 0.973 | 0.024 | 0.126 |
| astronaut in front of a brick wall, no box (builds the wall) | TripoSR 256 | 148,576 | 0.877 | 0.983 | 0.044 | 0.218 |
| monitor on a cluttered desk | TripoSR 256 | 132,732 | 0.865 | 0.962 | 0.053 | 0.130 |
| Monstree, 41 photos, poses only | pycolmap SfM | - | - | - | - | - |
| Monstree, sparse fallback | SfM points -> Poisson | 8,291 | n/a | n/a | n/a | n/a |
| Monstree, dense | OpenMVS | 547,790 in the object box | n/a | n/a | n/a | n/a |

Every row is a real run of this code, measured 27 December 2026 on MORVEX 2.6.1, mc 256, 1024
texture, cleanup on, one CPU core.

**Framed** is the raw comparison: the mesh as printed, against the prepared photo.
**Aligned** crops both sides to their own subject box before scoring, so a mesh that printed a
little small or large is not counted as a shape error. Framed is the stricter number and it is
the one to judge a print by; aligned is the fairer number for shape quality. Earlier versions of
this table quoted only the aligned figure, which reads better than the framed one, so both are
here now.


## Requirements

Measured, not guessed:

- **64-bit Windows 10 or 11.** Linux and macOS run from source. There is no 32-bit build, because
  PyTorch has no 32-bit Windows wheels.
- **A CPU. Any CPU.** No GPU, no CUDA, no drivers to install. The Windows verification run used a
  2-core runner with no graphics device at all.
- **RAM:** 2 GB is the floor for the fast preset; 8 GB runs everything measured here; 16 GB or more
  raises the multi-photo limits automatically (2200 px photos and Poisson depth 10 instead of
  1600 px and 9). Peak memory measured on a fast single-photo conversion: 1.75 to 1.79 GB.
- **Disk:** 2.97 GB unzipped (the zip is 1.63 GB), plus room for the models you make.
- **Time on one CPU core:** about 45 s for the fast preset on a 2-core runner, about two minutes
  for a 256-resolution mesh with a 1024 texture on one core. The High preset takes longer and buys
  a smoother surface, not more detail: measured 0.8797 to 0.8778 shape IoU for 2.3x the triangles.
- **No internet after the download.** The weights ship inside the folder.


## Quickstart

### Windows 64-bit (the intended way)

Download the zip from the latest release: **[Releases](https://github.com/youssef1-m/MORVEX/releases/latest)** - file `MORVEX_portable_win64.zip`, 1.63 GB.

1. Unzip the whole `MORVEX` folder (about 2.97 GB unzipped). Do not install anything; there is no installer and no admin rights needed.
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


## Several photos of one object (multi-photo mode)

![One photo against 41 photos](assets/multi-vs-single.png)

Same subject, same app, same machine. Top row: one photo through the single-photo path, 116,782
faces, watertight, and useless as a copy of a textured surface. Bottom row: the same subject from
41 photos through the dense path, 546,380 faces, with the bark, the knots and the dark hollow
measured rather than invented. That is what "more detail" looks like when it is real, and it is
why the multi-photo path exists.

### How to shoot it

- **20 to 60 photos**, walking around the object. Fewer than 20 usually will not fuse and the app
  says so instead of returning a blob.
- **Overlap about 70%.** Every point on the object should be in at least three photos.
- **Fill the frame** and keep the whole object in every shot. Do not zoom between photos.
- **Even light, no flash, no motion blur.** Overcast daylight is ideal. Matte objects work; glass,
  mirrors and shiny plastic do not.
- **A static subject and a plain background.** Anything that moves between photos becomes ghost
  geometry.
- **Two passes are better than one:** a ring at eye level, then a ring higher up looking down.

Then select all the photos in the window at once. The app switches to the multi-photo path by
itself when it is given more than one file.

### What it produces, and what to expect

- **A measured surface, not a guess.** Camera poses come from pycolmap (COLMAP); the dense mesh
  from OpenMVS. Nothing is hallucinated.
- **An open shell, usually.** Photogrammetry reconstructs the surface the photos actually saw, so
  the result is normally **not watertight**. Every multi-photo run now ends with a plain verdict
  line that says how many faces, how many pieces, and whether it is a closed solid or a surface
  that needs repair in a slicer. It no longer calls an open shell a success.
- **Minutes, not seconds.** 41 photos at 800 px took 1,677 s on a 2-core Windows runner. His
  32 GB machine raises the photo resolution to 2200 px and the Poisson depth to 10 automatically,
  which costs time and buys surface detail.
- **What it is not:** a learned multi-view model. Checkpoints like Hunyuan3D-2mv or TripoSG fuse
  views properly, but they need a CUDA GPU with several gigabytes of memory. Shipping a heuristic
  and calling it inference would be dishonest, so the split is honest: one photo -> TripoSR
  (guesses the back), many photos -> photogrammetry (measures it).

CLI equivalent:

```
python worker.py photo1.jpg,photo2.jpg,photo3.jpg out_dir --multiview
```

## Fully local, free, no account

MORVEX runs entirely on your own computer. There is no API, no account, no key, no sign-up and
nothing to pay. It works with the internet switched off, and your photos never leave the
machine. The models it uses are already inside this folder.


## Symmetry prior (one photo, symmetric objects)

`--symmetry auto|on|off` (default `auto`). When the photo's silhouette is left-right symmetric enough (score >= 0.90), the visible half is mirrored across the view plane and welded with a smoothed seam, instead of trusting the network's invented back. On an asymmetric object (a teapot with a side handle) the gate keeps it off. This is a prior, not inference: it assumes the object is symmetric, which is right for figurines and wrong for most real things.

Current state, honestly: the mirrored result still has a flat back, because slicing the visible half leaves a cap plane that mirroring turns into a wall. It is behind a flag and off by default for photos that are not clearly symmetric (score below 0.90). Treat it as experimental.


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

MORVEX's own source is MIT. See [LICENSE](LICENSE).

The portable folder ships other people's work under their own licences, and the two biggest pieces
are copyleft: **Blender as a Python module (bpy 4.2, GPL-3.0)** is what writes the `.blend` and
`.fbx` files, and **OpenMVS 2.4 (AGPL-3.0)** is what the multi-photo dense path runs. Both are
included so the app works offline with nothing to install, and both keep their licences: source is
at [blender.org/download/source-code](https://www.blender.org/download/source-code/) and
[github.com/cdcseacave/openMVS](https://github.com/cdcseacave/openMVS).

Every bundled component, with version, licence and source link, is listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The full licence texts are in
[LICENSES/](LICENSES/) and inside the portable folder at `MORVEX/LICENSES/`, so they travel with the
download instead of being a link someone has to chase.

The model weights are not in this repository (2 GB of binaries); they are included in the portable
release folder.
