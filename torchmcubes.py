"""Shim: torchmcubes is not on PyPI for this build; tsr.models.isosurface imports it
at module load. Provide the same call signature backed by scikit-image."""
import numpy as np
import torch


def marching_cubes(volume, level):
    from skimage import measure
    vol = volume.detach().cpu().numpy() if isinstance(volume, torch.Tensor) else np.asarray(volume)
    v, f, _, _ = measure.marching_cubes(vol, level=float(level))
    # skimage returns (i, j, k); torchmcubes returns the reversed order, and the
    # TripoSR caller swaps [2,1,0] to compensate. Reverse here so that swap lands
    # on the right axis order instead of transposing the mesh.
    v = v[:, ::-1]
    return torch.from_numpy(np.ascontiguousarray(v.astype(np.float32))), torch.from_numpy(f.astype(np.int64))
