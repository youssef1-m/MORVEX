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

## Note on OpenMVS (AGPL-3.0)

OpenMVS is strong copyleft. This app does not link against it: it runs OpenMVS's own
executables (`InterfaceCOLMAP`, `DensifyPointCloud`, `ReconstructMesh`, `TextureMesh`)
as separate programs. If you redistribute the portable folder with OpenMVS inside it,
keep OpenMVS's licence text and make its corresponding source available
(https://github.com/cdcseacave/openMVS). If that is a problem for how you plan to
distribute the app, ship the folder without OpenMVS: the app detects it is missing and
falls back to the sparse surface, and says so in its output.
