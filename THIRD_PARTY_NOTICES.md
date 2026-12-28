# Third-party notices

MORVEX itself is MIT licensed (see [LICENSE](LICENSE)). The portable Windows folder it ships as
contains other people's work, under their own licences. This file lists all of it, and the full
licence texts are in [LICENSES/](LICENSES/) and inside the portable folder at `MORVEX/LICENSES/`.

If you redistribute the portable folder, you are redistributing all of this with it, and these
licences travel with it.

## The big two

| Component | Version | Licence | Where it lives | Source |
| --- | --- | --- | --- | --- |
| **Blender as a Python module (bpy)** | 4.2.0 | **GPL-3.0** (the bpy wheel's own metadata; Blender itself is GPL-2.0-or-later) | `python/Lib/site-packages/bpy` and `bpy-4.2.0.data`, about 615 MB of the 1.63 GB download | https://www.blender.org/download/source-code/ and https://pypi.org/project/bpy/4.2.0/ |
| **OpenMVS** | 2.4.0 (Windows x64) | **AGPL-3.0** | `openmvs/` (InterfaceCOLMAP, DensifyPointCloud, ReconstructMesh, TextureMesh) | https://github.com/cdcseacave/openMVS |

**bpy** writes the `.blend` and `.fbx` files. It is the unmodified official 4.2.0 wheel from PyPI,
which is a build of Blender 4.2 LTS; Blender's corresponding source is published by the Blender
Foundation at the link above. GPL-3.0 obligations apply to redistributing this folder with bpy
inside it: keep this notice and the licence texts, and make the corresponding source available.
If you would rather not carry a GPL component, delete the `bpy` folder and the app skips `.blend`
and `.fbx` with a plain message; the other five formats are unaffected.

**OpenMVS** is strong copyleft and is run as separate executables, never linked into the app. Its
source for 2.4.0 is the GitHub repository above (tag `v2.4.0`). If you redistribute the folder with
OpenMVS inside it, the AGPL-3.0 applies to that redistribution. Delete the `openmvs` folder and the
multi-photo path falls back to the sparse surface and says so.

## Models and engine code

| Component | Licence | What it is | Source |
| --- | --- | --- | --- |
| TripoSR (Stability AI, Tripo AI) | MIT | single-photo reconstruction engine, code in `app/tsr`, weights `weights/model_bf16.ckpt` | https://github.com/VAST-AI-Research/TripoSR |
| U2Net / Silueta (rembg) | MIT | background removal, `weights/u2net.onnx` | https://github.com/danielgatis/rembg |
| DINOv2 image encoder config | Apache-2.0 | the config shipped beside the weights | https://github.com/facebookresearch/dinov2 |
| Python runtime 3.11.18 (python-build-standalone) | PSF-2.0 for CPython, MIT for the build | `python/` | https://github.com/astral-sh/python-build-standalone |

## Python packages inside `python/Lib/site-packages`

Every package that ships in the folder, read from its own installed metadata:

| Component | Version | Licence | Source |
| --- | --- | --- | --- |
| annotated-types | 0.9.0 | MIT | https://github.com/annotated-types/annotated-types |
| antlr4-python3-runtime | 4.13.2 | BSD-3-Clause | http://www.antlr.org |
| asttokens | 3.0.2 | Apache-2.0 | https://github.com/gristlabs/asttokens |
| attrs | 26.1.0 | see the package metadata | https://www.attrs.org/ |
| blinker | 1.9.0 | MIT | https://discord.gg/pallets |
| bpy | 4.2.0 | GPL-3.0 | https://www.blender.org |
| certifi | 2026.11.20 | MPL-2.0 | https://github.com/certifi/python-certifi |
| charset-normalizer | 3.5.3 | MIT | https://github.com/jawah/charset_normalizer/blob/master/CHANGELOG.md |
| click | 8.5.1 | see the package metadata | https://click.palletsprojects.com/page/changes/ |
| colorama | 0.4.6 | BSD-3-Clause | https://github.com/tartley/colorama |
| coloredlogs | 15.0.1 | MIT | https://coloredlogs.readthedocs.io |
| comm | 0.2.3 | BSD-3-Clause | https://github.com/ipython/comm |
| ConfigArgParse | 1.10.2 | MIT | https://github.com/bw2/ConfigArgParse |
| dash | 4.5.2 | MIT | https://plotly.com/dash |
| einops | 0.8.2 | MIT | https://github.com/arogozhnikov/einops |
| executing | 2.3.0 | MIT | https://github.com/alexmojaki/executing |
| fastjsonschema | 2.22.3 | BSD-3-Clause | https://github.com/horejsek/python-fastjsonschema |
| filelock | 4.7.0 | see the package metadata | https://py-filelock.readthedocs.io/en/latest/changelog.html |
| Flask | 3.1.3 | see the package metadata | https://flask.palletsprojects.com/page/changes/ |
| flatbuffers | 26.12.11 | Apache-2.0 | https://google.github.io/flatbuffers/ |
| fsspec | 2026.9.0 | see the package metadata | https://filesystem-spec.readthedocs.io/en/latest/changelog.html |
| huggingface-hub | 0.19.4 | Apache-2.0 | https://github.com/huggingface/huggingface_hub |
| humanfriendly | 10.1 | MIT | https://humanfriendly.readthedocs.io |
| idna | 3.22 | see the package metadata | https://github.com/kjd/idna/blob/master/HISTORY.md |
| ImageIO | 2.39.0 | see the package metadata | https://github.com/imageio/imageio |
| importlib_metadata | 10.2.0 | see the package metadata | https://github.com/python/importlib_metadata |
| ipython | 9.19.1 | see the package metadata | https://ipython.org |
| ipython_pygments_lexers | 1.2.0 | see the package metadata | https://github.com/ipython/ipython-pygments-lexers |
| ipywidgets | 8.1.9 | BSD-3-Clause | http://jupyter.org |
| itsdangerous | 2.2.0 | BSD-3-Clause | https://itsdangerous.palletsprojects.com/changes/ |
| janus | 2.1.1 | see the package metadata | https://gitter.im/aio-libs/Lobby |
| jedi | 0.20.2 | MIT | https://github.com/davidhalter/jedi |
| Jinja2 | 3.1.6 | BSD-3-Clause | https://jinja.palletsprojects.com/changes/ |
| jsonschema | 4.26.0 | see the package metadata | https://github.com/python-jsonschema/jsonschema |
| jsonschema-specifications | 2025.9.1 | see the package metadata | https://jsonschema-specifications.readthedocs.io/ |
| jupyter_core | 5.9.1 | see the package metadata | https://jupyter.org |
| jupyterlab_widgets | 3.0.17 | BSD-3-Clause | https://github.com/jupyter-widgets/ipywidgets |
| lazy-importer | 0.1.0 | see the package metadata | https://pypi.org/project/lazy-importer/ |
| lazy-loader | 0.6 | see the package metadata | https://scientific-python.org/specs/spec-0001/ |
| lxml | 6.2.1 | BSD-3-Clause | https://lxml.de/ |
| mapbox_earcut | 2.1.0 | ISC | https://github.com/skogler/mapbox_earcut_python |
| MarkupSafe | 3.0.4 | see the package metadata | https://palletsprojects.com/donate |
| matplotlib-inline | 0.2.2 | see the package metadata | https://github.com/ipython/matplotlib-inline |
| mpmath | 1.4.1 | see the package metadata | https://mpmath.org/ |
| narwhals | 2.31.0 | see the package metadata | https://github.com/narwhals-dev/narwhals |
| nbformat | 5.11.1 | BSD-3-Clause | https://jupyter.org |
| nest-asyncio | 1.6.0 | BSD-3-Clause | https://github.com/erdewit/nest_asyncio |
| networkx | 3.6.1 | see the package metadata | https://networkx.org/ |
| numpy | 2.4.6 | see the package metadata | https://numpy.org |
| omegaconf | 2.4.0 | BSD-3-Clause | https://github.com/hydra-ecosystem/omegaconf |
| onnxruntime | 1.32.0 | MIT | https://onnxruntime.ai |
| open3d | 0.20.0 | MIT | https://www.open3d.org |
| packaging | 26.4 | see the package metadata | https://packaging.pypa.io/ |
| parso | 0.8.8 | MIT | https://github.com/davidhalter/parso |
| pillow | 13.0.0 | see the package metadata | https://pillow.readthedocs.io/en/stable/releasenotes/index.html |
| pip | 26.3.1 | see the package metadata | https://pip.pypa.io/en/stable/news/ |
| platformdirs | 4.16.0 | see the package metadata | https://platformdirs.readthedocs.io/en/latest/changelog.html |
| plotly | 7.3.0 | MIT | https://plotly.com/python/ |
| prompt_toolkit | 3.0.53 | BSD-3-Clause | https://github.com/prompt-toolkit/python-prompt-toolkit |
| protobuf | 7.37.1 | BSD-3-Clause | https://developers.google.com/protocol-buffers/ |
| psutil | 7.2.2 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| pure_eval | 0.2.4 | MIT | http://github.com/alexmojaki/pure_eval |
| pycolmap | 4.2.1 | BSD-3-Clause | https://github.com/colmap/colmap |
| pydantic | 2.14.4 | see the package metadata | https://github.com/pydantic/pydantic |
| pydantic_core | 2.50.5 | see the package metadata | https://github.com/sponsors/samuelcolvin |
| Pygments | 2.21.1 | see the package metadata | https://pygments.org |
| PyYAML | 6.0.5 | MIT | https://pyyaml.org/ |
| referencing | 0.37.0 | see the package metadata | https://referencing.readthedocs.io/ |
| regex | 2026.12.31 | see the package metadata | https://github.com/mrabarnett/mrab-regex |
| requests | 2.34.2 | Apache-2.0 | https://requests.readthedocs.io |
| retrying | 1.4.2 | see the package metadata | https://github.com/groodt/retrying |
| rpds-py | 2026.9.1 | see the package metadata | https://rpds.readthedocs.io/ |
| rtree | 1.4.1 | MIT (Python wrapper); libspatialindex is LGPL-2.1 | https://rtree.readthedocs.io |
| safetensors | 0.8.0 | Apache-2.0 | https://github.com/huggingface/safetensors |
| scikit-image | 0.26.0 | BSD-3-Clause | https://scikit-image.org |
| scipy | 1.17.1 | BSD-3-Clause | https://scipy.org/ |
| setuptools | 84.2.1 | see the package metadata | https://github.com/pypa/setuptools |
| shapely | 2.2.0 | BSD-3-Clause | https://shapely.readthedocs.io/ |
| stack-data | 0.6.3 | MIT | http://github.com/alexmojaki/stack_data |
| sympy | 1.14.0 | BSD-3-Clause | https://sympy.org |
| tifffile | 2026.3.3 | BSD-3-Clause | https://www.cgohlke.com |
| tokenizers | 0.14.1 | Apache-2.0 | https://github.com/huggingface/tokenizers |
| torch | 2.4.1+cpu | BSD-3-Clause | https://pytorch.org/ |
| torchvision | 0.19.1+cpu | BSD-3-Clause | https://github.com/pytorch/vision |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | https://tqdm.github.io |
| traitlets | 5.16.1 | BSD-3-Clause | https://github.com/ipython/traitlets |
| transformers | 4.35.0 | Apache-2.0 | https://github.com/huggingface/transformers |
| trimesh | 5.2.6 | MIT | https://github.com/mikedh/trimesh |
| typing_extensions | 4.16.0 | see the package metadata | https://github.com/python/typing_extensions/issues |
| typing-inspection | 0.4.5 | see the package metadata | https://github.com/pydantic/typing-inspection |
| urllib3 | 2.8.1 | see the package metadata | https://github.com/urllib3/urllib3/blob/main/CHANGES.rst |
| wcwidth | 0.9.6 | MIT | https://github.com/jquast/wcwidth |
| Werkzeug | 3.1.9 | see the package metadata | https://werkzeug.palletsprojects.com/page/changes/ |
| widgetsnbextension | 4.0.16 | BSD-3-Clause | http://jupyter.org |
| zipp | 4.1.2 | see the package metadata | https://github.com/jaraco/zipp |

Where the licence column says "see the package metadata", the package's `*.dist-info/METADATA`
file inside `python/Lib/site-packages` carries its own licence text, and that file ships with it.

The Python packages fall into three groups: the ones the app imports (torch, torchvision, numpy,
Pillow, trimesh, onnxruntime, scipy, scikit-image, open3d, pycolmap, transformers, tokenizers,
safetensors, omegaconf, einops, huggingface_hub, lxml, shapely, rtree, mapbox-earcut), the
transitive dependencies those need, and a group of notebook and web packages (ipython, jupyter
core, plotly, dash, flask and friends) that arrived with the Open3D dependency closure and are not
used by the app. They are listed here because they are shipped, not because they are needed; a
future build will drop them.

## Not bundled

The multi-photo path needs no other downloads. Nothing in the folder phones home: there is no
account, no key, and no network call at runtime.
