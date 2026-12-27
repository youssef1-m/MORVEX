# Third-party components

| Component | Licence | How it is used |
| --- | --- | --- |
| TripoSR (Stability AI, Tripo AI) | MIT | single-photo reconstruction engine, weights downloaded |
| U2Net / Silueta (rembg) | MIT | background removal, weights downloaded |
| PyTorch | BSD-3-Clause | inference runtime |
| onnxruntime | MIT | U2Net inference |
| trimesh, numpy, Pillow, scipy, scikit-image | MIT / BSD | geometry, imaging, meshing |
| pycolmap (COLMAP) | BSD-3-Clause (COLMAP) | structure-from-motion for multi-photo mode |
| Open3D | MIT | Poisson surface for the sparse fallback |
| OpenMVS | **AGPL-3.0** | dense multi-photo reconstruction, invoked as a separate executable |
| Blender as a Python module (bpy 4.2 LTS) | **GPL-3.0** | writes the `.blend` and `.fbx` files, imported as a Python module inside the portable folder |

## Note on OpenMVS (AGPL-3.0)

OpenMVS is strong copyleft. This app does not link against it: it runs OpenMVS's own
executables (`InterfaceCOLMAP`, `DensifyPointCloud`, `ReconstructMesh`, `TextureMesh`)
as separate programs. If you redistribute the portable folder with OpenMVS inside it,
keep OpenMVS's licence text and make its corresponding source available
(https://github.com/cdcseacave/openMVS). If that is a problem for how you plan to
distribute the app, ship the folder without OpenMVS: the app detects it is missing and
falls back to the sparse surface, and says so in its output.

## Note on Blender as a Python module (GPL-3.0)

The portable folder ships `bpy` (Blender 4.2 LTS) so the app can write a real `.blend` and a
`.fbx` without asking anyone to install Blender. bpy is GPL-3.0. MORVEX itself is MIT and is a
separate program that imports bpy as a library, but if you redistribute the portable folder with
bpy inside it, GPL-3.0 applies to that redistribution: keep Blender's licence text, and make the
corresponding source available (https://www.blender.org/download/source-code/). Blender's source
for any released version is published by the Blender Foundation, and the version shipped here is
the unmodified official 4.2 LTS wheel from PyPI. If you would rather not carry a GPL component,
remove the `bpy` folder: the app then skips `.blend` and `.fbx` and says so in its result line,
and the other five formats are unaffected.
