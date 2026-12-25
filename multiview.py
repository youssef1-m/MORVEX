"""Multi-photo reconstruction: measured geometry, not guessed.

Stack: pycolmap (COLMAP) structure-from-motion, PatchMatch stereo and stereo fusion,
then Open3D Poisson for a surface, then trimesh for export. CPU only, no network.

This is photogrammetry. It needs overlapping coverage: 20-30 photos walking around the
object. With 3-4 photos it will not fuse, and the app says so instead of returning junk.
"""
import os, shutil, time
import numpy as np


def prepare_workspace(images, workdir):
    ws = os.path.join(workdir, 'colmap')
    img_dir = os.path.join(ws, 'images')
    os.makedirs(img_dir, exist_ok=True)
    names = []
    for i, src in enumerate(images):
        dst = os.path.join(img_dir, f'view_{i:03d}{os.path.splitext(src)[1].lower()}')
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copyfile(src, dst)
        names.append(os.path.basename(dst))
    return ws, img_dir, names


def run_sfm(ws, img_dir, names, max_image_size=1600, log=print):
    import pycolmap
    db = os.path.join(ws, 'database.db')
    if os.path.exists(db):
        os.remove(db)
    sparse = os.path.join(ws, 'sparse')
    os.makedirs(sparse, exist_ok=True)
    t = time.time()
    ropts = pycolmap.ImageReaderOptions()
    for k, v in (('camera_model', 'OPENCV'), ('single_camera', True),
                 ('single_camera_per_folder', False)):
        try:
            setattr(ropts, k, v)
        except Exception:
            pass
    pycolmap.extract_features(db, img_dir, image_names=names,
                              camera_mode=pycolmap.CameraMode.AUTO, reader_options=ropts)
    log(f'features {time.time() - t:.1f}s')
    t = time.time()
    pycolmap.match_exhaustive(db)
    log(f'matching {time.time() - t:.1f}s')
    t = time.time()
    maps = pycolmap.incremental_mapping(db, img_dir, sparse)
    log(f'mapping {time.time() - t:.1f}s')
    if not maps:
        return None
    rec = maps[0]
    log(f'reconstruction: {rec.num_registered_images()} images, {rec.num_points3D()} points')
    return sparse


def run_mvs(ws, sparse, max_image_size=1600, geom_consistency=True, log=print):
    import pycolmap
    opts = pycolmap.PatchMatchOptions()
    try:
        opts.max_image_size = max_image_size
        opts.geom_consistency = geom_consistency
    except Exception:
        pass
    t = time.time()
    pycolmap.patch_match_stereo(ws, workspace_format='COLMAP', options=opts)
    log(f'patchmatch {time.time() - t:.1f}s')
    ply = os.path.join(ws, 'fused.ply')
    t = time.time()
    pycolmap.stereo_fusion(ply, ws, workspace_format='COLMAP')
    log(f'fusion {time.time() - t:.1f}s -> {ply}')
    return ply


def poisson_mesh(ply, out_stl, depth=9, density_trim=0.02, log=print):
    import open3d as o3d
    pcd = o3d.io.read_point_cloud(ply)
    log(f'points: {len(pcd.points)}')
    if len(pcd.points) < 1000:
        raise RuntimeError('too few points; the photos probably did not overlap enough')
    pcd, _ = pcd.remove_statistical_outlier(nb_neighbors=20, std_ratio=2.0)
    pcd.estimate_normals()
    pcd.orient_normals_consistent_tangent_plane(30)
    mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(pcd, depth=depth)
    densities = np.asarray(densities)
    if density_trim > 0:
        keep = densities > np.quantile(densities, density_trim)
        mesh.remove_vertices_by_mask(~keep)
    mesh.compute_vertex_normals()
    o3d.io.write_triangle_mesh(out_stl, mesh)
    log(f'mesh: {len(mesh.triangles)} triangles')
    return out_stl


def reconstruct(images, outdir, max_image_size=1600, poisson_depth=9, log=print):
    os.makedirs(outdir, exist_ok=True)
    ws, img_dir, names = prepare_workspace(images, outdir)
    sparse = run_sfm(ws, img_dir, names, max_image_size=max_image_size, log=log)
    if sparse is None:
        raise RuntimeError('structure-from-motion failed: no camera poses. '
                           'This usually means too few overlapping photos.')
    ply = run_mvs(ws, sparse, max_image_size=max_image_size, log=log)
    stl = poisson_mesh(ply, os.path.join(outdir, 'multiview.stl'), depth=poisson_depth, log=log)
    return {'stl': stl, 'ply': ply, 'views': len(images), 'workspace': ws}
