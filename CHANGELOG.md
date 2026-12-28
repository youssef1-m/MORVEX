# Changelog

All notable changes to MORVEX. The version here always matches the VERSION file.

## [2.8.2] - 2026-12-28

### Documentation and licence compliance, no engine changes
- `THIRD_PARTY_NOTICES.md` lists every component in the portable folder with its version, licence
  and source link, read from each installed package's own metadata. That is 95 Python packages
  plus bpy, OpenMVS, the TripoSR engine and weights, U2Net, the DINOv2 config and the Python
  runtime.
- The full licence texts now ship **inside** the portable folder at `MORVEX/LICENSES/` (GPL-2.0,
  GPL-3.0, AGPL-3.0, LGPL-2.1, MPL-2.0, Apache-2.0, BSD-3-Clause, MIT, PSF-2.0), instead of being
  a link someone has to chase. `README.txt` inside the folder points at them.
- The README licence section now says plainly that the source is MIT while the folder carries
  Blender (GPL-3.0) and OpenMVS (AGPL-3.0), with both source links, and that neither is stripped
  because offline-first is the point of the app.

## [2.8.1] - 2026-12-27

### Fixed
- The window now fits the screen it opens on instead of assuming 730 px are available. On a
  768-tall display, or inside a VM window, the taskbar left less than that, so the machine line and
  the log sat under the bottom edge. Height and width are clamped to the actual screen, and the
  minimum size is clamped too so a small screen cannot be over-constrained.

## [2.8.0] - 2026-12-27

### Multi-photo becomes something a person can use
- The window accepts several photos at once and switches to the multi-photo path by itself. Before
  this, the only way in was a comma-separated command line.
- Every multi-photo run ends with a verdict line in plain words: how many faces, how many pieces,
  and whether it is a closed solid or an open surface that needs repair before printing.
  Photogrammetry usually returns an open shell, and calling that "success" without saying so was
  the real gap.
- README gains a shooting guide (how many photos, how much overlap, light, subject, two rings) and
  an honest comparison against a single photo: the same subject gave 116,782 faces and a watertight
  blob from one photo, and 546,380 faces of measured bark and knots from 41 photos.
- The machine line reports the CPU model, since two machines with identical core and RAM counts
  measured 80x apart.

### Note on the dense path
It works. I said otherwise earlier today because I rendered an untextured mesh at the wrong scale
and judged a photogrammetry shell by its grey silhouette. The mesh was fine; the check was not.

## [2.7.4] - 2026-12-27

### Added
- The machine line reports the CPU model. Two verification runs with the same core count and the
  same RAM have measured 80x apart on the reconstruct step, so cores and RAM do not identify the
  machine class; the processor does.

### Measured, and it settles the thread question
- Same release asset, same day, same 4-core / 16 GB runner class: default threads (4) took
  12.5 s in the reconstruct step and a whole job of 45.3 s; `MORVEX_THREADS=1` took 25.4 s and
  55.6 s. So the default thread count is correct and one thread is slower. The 961-965 s runs are
  not explained by threads and not by float type; the next run will carry the CPU model and that
  is the remaining variable.

## [2.7.3] - 2026-12-27

### Added
- `MORVEX_THREADS` sets the torch thread count, and the machine line now prints the value in use.
  Reason: the identical code measured a 11.7 s reconstruct step on a 2-core CI runner and 961-965 s
  on a 4-core one, twice, in two different float types. That is not a dtype effect and it is not a
  core-count effect; it is what shared vCPUs do to a multi-threaded BLAS. `MORVEX_THREADS=1` is the
  first thing to try on a machine that looks inexplicably slow, and the app now says which value it
  used so the next report is diagnosable.

## [2.7.2] - 2026-12-27

### Reverted, with the measurement that forced it
- 2.7.1 chose the float type by timing a 768x768 matrix multiply. That probe measures a different
  workload from this one (the encoder is convolution-heavy and memory-bound), so the choice it
  made was not evidence-based. bf16 is the default again everywhere, because bf16 is the only
  float type measured fast here; `--dtype fp32` stays as an escape hatch. Correction to what this
  entry said when it was written: the 961 s run that prompted the revert was on a 4-core CI runner
  and the 11.7 s run on a 2-core one, and 2.7.2's own verification then measured 965 s with bf16 on
  the same 4-core class, so the slowdown was the runner, not the float type. The dtype probe is
  still gone, because it never measured the real workload.
- The window no longer preselects High on big-RAM machines. Measured, High is 0.8797 -> 0.8778
  shape IoU for 2.3x the triangles, and on the 16 GB runner it turned a 44 s job into a 1004 s
  job for no gain. Fast is the default on every machine now, and the suggestion line says why.

## [2.7.1] - 2026-12-27

### Fixed
- `--dtype auto` reported "native bf16: unknown" on Windows and fell back to bf16, which is
  exactly the emulation cost the setting exists to avoid. The app now times a bf16 matrix
  multiply against the same in fp32 and uses whichever is faster on that machine, printing both
  numbers. On the machine here bf16 measured 0.004 s against fp32's 0.016 s; on a CPU without
  native bf16 the order flips and the app picks fp32.

## [2.7.0] - 2026-12-27

### Changed (fitted to the machine the app actually runs on)
- The machine line now reports whether the CPU has bf16 in silicon. `--dtype auto` (the default)
  uses bf16 only where it is native and fp32 everywhere else, so an 11th-gen Intel CPU is not
  paying for bf16 emulation. `--dtype bf16|fp32` forces either.
- The window preselects the quality the machine can carry: High on 16 GB or more, Fast below.
  The worker prints the suggestion with the reason ("16 GB RAM: room for a finer mesh").
- Multi-photo defaults scale with RAM: 2200 px photos and Poisson depth 10 on 16 GB or more,
  1600 px and depth 9 below. The dense stage is the one place where more RAM buys real detail.

### Not changed, because it was measured and it does not help
- Marching-cubes resolution 256 -> 384: shape IoU 0.8797 -> 0.8778, colour 0.0463 -> 0.0408 on the
  same photo, for 2.3x the triangles.
- Texture 1024 -> 2048: identical numbers to four decimals. A bigger machine does not make a
  single photo more detailed; the missing detail is on the side the camera never saw.

## [2.6.3] - 2026-12-27

### Fixed (found by looking at the window screenshot from the 2.6.2 run)
- The log line wrapped in the middle of a word ("CUDA u / sable: no"), because the Tk text widget
  defaulted to character wrapping. It wraps on words now.
- The window was 600x700 and the two new rows pushed the log area off the bottom edge. The window
  is 620x730 and the log is four lines instead of seven, so the machine line is fully visible.

## [2.6.2] - 2026-12-27

### Added
- The window has a **Keep every object in the photo** checkbox. Off by default: the biggest
  object is cut out and the rest of the frame is dropped. Tick it when the photo has two things
  you want, or when the thing you want is not the biggest; it passes `--no-isolate` to the worker.

## [2.6.1] - 2026-12-27

### Changed
- Every run now reports both scores: **framed** (raw, the mesh as printed against the photo) and
  **aligned** (both sides cropped to their own subject box first). Earlier tables quoted only the
  aligned figure, which reads better than the framed one; the README now shows both side by side.
- README results table re-measured end to end on 2.6.1: chair 0.770 framed / 0.956 aligned,
  teapot 0.591 / 0.973, astronaut on a desk 0.877 / 0.983, monitor on a desk 0.865 / 0.962.
- README corrected where it had gone stale: the dense OpenMVS stage has now run (41 photos,
  19,797 points, 547,790 faces kept inside the object box, 1502.7 s on a 2-core runner), the
  zip is 1.63 GB and 2.97 GB unzipped, and the old "160 vs 256 resolution" sentence is replaced
  by the measured Fast vs High comparison.

## [2.6.0] - 2026-12-27

### Changed
- Subject mask is binarised at 0.5, closed, and cut down to the main object before
  reconstruction. Clutter around the subject is no longer rebuilt as floating geometry.
  Measured on the messy-desk photo: shape IoU 0.6596 -> 0.865 framed, colour RMSE 0.1555 ->
  0.053. Clean photos unchanged (chair 0.7702 / 0.0861 before and after).
- New `--no-isolate` flag keeps every object in the frame instead of only the main one.

## [1.8.5] - 2026-12-25

### Fixed
- The repo was out of sync with the working tree: `cutout.py` in the repo lacked
  `embedded_alpha`, so the Windows run died with "module 'cutout' has no attribute
  'embedded_alpha'". All app modules are now copied over before each build, and this release
  carries the current code.

## [1.8.1] - 2026-12-25

### Fixed (found by the first Windows CI run)
- `transformers` failed to import on Windows: `No module named 'httpcore2'`. huggingface_hub
  is now pinned to 0.19.4 with tokenizers 0.14.1, matching the versions that work here.
- `open3d` failed to import: `No module named 'pydantic'`. pydantic and pydantic-core are now
  bundled.
- shapely, rtree and mapbox_earcut were missing from the bundle (the wheel cache was reused
  from before they were added); the bundle script now always refreshes its wheel set.
- xatlas has no Windows wheel for CPython 3.11; it is optional in the app, so CI no longer
  requires it.

## [1.7.1] - 2026-12-25

### Added
- `preflight.py`: the app checks that its own runtime loads before starting (numpy, pillow,
  trimesh, torch, onnxruntime) and, when a DLL is missing, says plainly that the Microsoft
  Visual C++ runtime is the likely cause and gives the one link that fixes it, instead of a
  raw ImportError.
- `worker.py --openmvs-dir` and `--dense auto|openmvs|sparse`; the multi-photo result now
  reports which engine produced the mesh.

## [1.7.0] - 2026-12-25

### Added
- GitHub Actions workflow `windows-verify` (manual or on a version tag) that runs on a real
  Windows runner: downloads the release asset, imports every bundled dependency and prints
  versions, runs the single-photo pipeline end to end, runs the multi-photo pipeline on the
  41-photo Monstree set including the OpenMVS dense stage, checks the GUI import, and uploads
  logs plus the produced meshes as artifacts. Fails loudly on any import or run error.
- `worker.py --openmvs-dir` and `--dense auto|openmvs|sparse`; the multi-photo result line
  now reports which engine produced the mesh.

## [1.6.1] - 2026-12-25

### Added
- Results table in the README: every measured test on one CPU core, with the two
  automatic-crop rows on cluttered photos marked as not meaningful and the dense OpenMVS
  row left empty because that stage has never run.

## [1.6.0] - 2026-12-25

### Changed
- The portable folder now bundles pycolmap and open3d (plus their dependencies) inside the
  bundled Python, so multi-photo mode needs nothing installed and no internet. Release
  folder 2,225,801,157 bytes (2.23 GB), zip 1,269,418,863 bytes (1.27 GB).
- End-user README in the folder no longer tells anyone to run pip.

## [1.5.0] - 2026-12-25

### Added
- OpenMVS dense CPU reconstruction for multi-photo mode: `InterfaceCOLMAP` ->
  `DensifyPointCloud` -> `ReconstructMesh` -> `TextureMesh`, driven as separate
  executables. Windows x64 CPU binaries (61 MB unpacked) are in the release folder.
- Automatic, explicit fallback: when OpenMVS is missing or fails, the mesh comes from a
  Poisson surface over the measured sparse SfM points, and the result reports
  `engine: openmvs-dense` or `engine: poisson-sparse`. No silent downgrade.
- `THIRD_PARTY.md` with licences, including the AGPL-3.0 note for OpenMVS.

### Known
- Dense stereo in pycolmap itself is GPU-only ("requires CUDA or HIP"), which is why
  OpenMVS is the dense engine on CPU.
- The dense path could not be executed in the build sandbox: the Linux OpenMVS build needs
  GLIBC 2.38 (not present here) and the Windows build cannot run on Linux. Its first true
  run is on a Windows machine.

## [1.4.1] - 2026-12-25

### Changed
- Symmetry mirror plane now passes through the mesh centroid instead of x=0; the old plane
  duplicated the geometry. Needs shapely, mapbox_earcut and rtree for the capped slice
  (added to requirements).

### Known
- The symmetry prior still produces a flat-backed shell: slicing the visible half leaves a
  cap plane, and mirroring that cap makes a wall instead of a plausible back. Measured on
  the astronaut (silhouette symmetry score 0.824, forced on): 136k faces, not watertight,
  back reads as a slab. Not good enough to ship as a quality feature; the default gate
  (0.90) keeps it off for that photo. Next attempt must bridge to the silhouette outline
  instead of capping flat.

## [1.4.0] - 2026-12-25

### Added
- Multi-photo mode (`--multiview`, comma-separated photos): pycolmap SfM + PatchMatch
  stereo + fusion + Open3D Poisson, CPU and offline. Honest limits documented: needs
  20-30 overlapping photos, will not fuse a 3-4 photo set.
- Symmetry prior (`--symmetry auto|on|off`) with a silhouette-symmetry gate so it does not
  fire on asymmetric objects.

### Known
- The multi-photo path is wired and its pycolmap calls run, but no real photo set was
  available in this sandbox to validate reconstruction quality: synthetic renders of a
  chair produced too few SIFT features for SfM to initialise, which is the expected result
  for featureless images, not a code fault. Needs a real 20-30 photo set to prove out.

## [1.3.1] - 2026-12-25

### Changed
- Quickstart now points at the GitHub release asset instead of describing a folder the
  reader does not have yet.

## [1.3.0] - 2026-12-25

### Added
- Portable Windows 64-bit build scripts and launcher: `run.bat`, `MORVEX.bat`,
  `build_exe.bat` (single .exe via PyInstaller on a Windows machine), `PORTABLE_README.txt`
  for the end user. The release folder ships Python 3.11 with tkinter, all wheels and the
  model weights inside `weights/`, so it runs offline with nothing installed.
  Assembled folder: 1.70 GB, zip 1.10 GB.

## [1.2.2] - 2026-12-25

### Added
- `convert_weights.py`: one command for the fp32-to-bf16 conversion instead of a long
  shell one-liner that overflowed the README code block.

## [1.2.1] - 2026-12-25

### Added
- Professional README: branding header, real result renders, honest limits, quickstart,
  architecture, troubleshooting, licence section.
- MIT licence, pipeline diagram, result screenshots from actual runs.

## [1.2.0] - 2026-12-25

### Added
- The window now opens a picker after you choose a photo: drag a box around the object,
  press "Use this box", and that region is what gets reconstructed. "Skip" falls back to
  the automatic crop. This is the default path because automatic cropping picks the
  biggest object, which is often not the one you want.

### Changed
- `worker.py` accepts the same `--crop-box` so the box can be scripted.

### Known
- tkinter is not installed in the build sandbox, so this window change is syntax-checked
  and logic-reviewed but not click-tested. The portable Windows build must ship a Python
  that includes tkinter (python-build-standalone does; the official "embeddable" zip does not).

## [1.1.0] - 2026-12-25

### Added
- Manual subject box: pass `--crop-box x0,y0,x1,y1` (fractions of the image) and the
  pipeline crops to that region before reconstruction, then segments inside it.
  This is the difference between modelling the object and modelling the desk behind it.

### Changed
- Colour comparison is now scale-invariant: mesh and photo are both cropped to their
  subject before scoring, so framing differences do not distort the numbers.

## [1.0.0] - 2026-12-25

### Added
- Offline photo-to-3D pipeline: U2Net cutout, crop-to-subject, TripoSR reconstruction,
  slab-chunked marching cubes, photo-projected vertex colour, UV texture bake,
  GLB/OBJ/STL export.
- Real texture map in the GLB (numpy cylindrical unwrap, because xatlas segfaults here).
- Silhouette-IoU and colour-RMSE scoring so quality changes are measured.
- Stage-wise runner for low-memory machines; Tk window; version in the window and `--version`.
- bf16 weights with a memory-mapped checkpoint and a meta-device skeleton: 2 GB RAM is enough.
