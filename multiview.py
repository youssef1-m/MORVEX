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

    def _counts(rec):
        try:
            return rec.num_registered_images(), rec.num_points3D()
        except AttributeError:
            return len(rec.images), len(rec.points3D)

    # COLMAP can split the set into several models. Use the biggest, not the first.
    model_id, rec = max(maps.items(), key=lambda kv: _counts(kv[1])[0])
    n_img, n_pts = _counts(rec)
    log(f'reconstruction: {len(maps)} model(s); best is {model_id} with {n_img} images, {n_pts} points')
    for mid, m in sorted(maps.items()):
        log(f'  model {mid}: {_counts(m)[0]} images, {_counts(m)[1]} points')
    return os.path.join(sparse, str(model_id))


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


def openmvs_bin(bindir):
    need = ('InterfaceCOLMAP', 'DensifyPointCloud', 'ReconstructMesh')
    exe = '.exe' if os.name == 'nt' else ''
    if not bindir:
        return None
    for n in need:
        if not os.path.exists(os.path.join(bindir, n + exe)):
            return None
    return bindir


def _log_files(dirs, since, limit=3):
    """Some Windows builds send their messages to a log file, not to stdout."""
    import glob
    out = []
    for d in dirs:
        for f in glob.glob(os.path.join(d or '.', '*.log')):
            try:
                if os.path.getmtime(f) >= since - 2:
                    with open(f, 'r', errors='replace') as fh:
                        out.append(f'{os.path.basename(f)}: ' + fh.read()[-600:])
            except OSError:
                pass
    return out[:limit]


def _run(cmd, log, cwd=None):
    import subprocess
    log('$ ' + ' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd)))
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, errors='replace', cwd=cwd)
    if p.returncode != 0:
        tail = ((p.stdout or '')[-500:] + ' | ' + (p.stderr or '')[-500:]).strip()
        extra = _log_files([os.path.dirname(cmd[0]), os.getcwd(), cwd], t0)
        msg = tail or '(no output)'
        if extra:
            msg += ' || log files: ' + ' ;; '.join(extra)
        raise RuntimeError(f'{os.path.basename(cmd[0])} failed with exit code '
                           f'{p.returncode}: {msg}')
    return p


def run_openmvs(ws, bindir, workdir, log=print, threads=None, sparse_model=None):
    """Dense CPU reconstruction with OpenMVS, driven as separate executables.

    OpenMVS is AGPL-3.0 and is invoked as its own program, not linked into this one.
    """
    exe = (lambda n: os.path.join(bindir, n + ('.exe' if os.name == 'nt' else '')))
    if threads is None:
        threads = max(1, (os.cpu_count() or 2))
    if sparse_model is None:
        sparse_model = os.path.join(ws, 'sparse', '0')
    os.makedirs(workdir, exist_ok=True)
    # OpenMVS only accepts PINHOLE cameras, and COLMAP solved these photos with OPENCV
    # lenses. Undistort the images and the model into a fresh workspace, which is the
    # honest fix: the pixels really are rectified, so PINHOLE is true for them.
    stage = os.path.join(workdir, 'colmap_in')
    stage_images = os.path.join(stage, 'images')
    try:
        import pycolmap
        t = time.time()
        pycolmap.undistort_images(stage, sparse_model, os.path.join(ws, 'images'))
        log(f'undistort {time.time() - t:.1f}s -> {stage}')
    except Exception as e:
        log('undistort unavailable, staging the model as-is: ' + repr(e))
        stage_sparse = os.path.join(stage, 'sparse')
        os.makedirs(stage_sparse, exist_ok=True)
        for f in ('cameras.bin', 'images.bin', 'points3D.bin', 'rigs.bin', 'frames.bin'):
            src = os.path.join(sparse_model, f)
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(stage_sparse, f))
        stage_images = os.path.join(ws, 'images')
    # OpenMVS resolves image names against the folder holding the .mvs, so keep the scene
    # next to the images and copy them flat as well: both layouts then resolve.
    for f in sorted(os.listdir(stage_images)):
        dst = os.path.join(stage, f)
        if not os.path.exists(dst):
            shutil.copyfile(os.path.join(stage_images, f), dst)
    scene = os.path.join(stage, 'scene.mvs')
    log(f'openmvs: input model {sparse_model} staged at {stage}, {threads} threads')
    _run([exe('InterfaceCOLMAP'), '-i', stage, '-o', scene,
          '--image-folder', stage_images], log, cwd=stage)
    _run([exe('DensifyPointCloud'), '-t', str(threads), scene], log, cwd=stage)
    dense = os.path.join(stage, 'scene_dense.mvs')
    mesh_scene = os.path.join(stage, 'scene_dense_mesh.mvs')
    try:
        _run([exe('ReconstructMesh'), dense, '-o', mesh_scene], log, cwd=stage)
    except RuntimeError as e:
        log('ReconstructMesh with -o failed, using its default output: ' + repr(e)[:200])
        _run([exe('ReconstructMesh'), dense], log, cwd=stage)
    mesh_ply = os.path.join(stage, 'scene_dense_mesh.ply')
    obj = None
    if os.path.exists(mesh_scene):
        _run([exe('TextureMesh'), '-o', os.path.join(stage, 'textured'), mesh_scene],
             log, cwd=stage)
        obj = os.path.join(stage, 'textured.obj')
        if not os.path.exists(obj):
            cands = [f for f in os.listdir(stage) if f.endswith('.obj')]
            obj = os.path.join(stage, cands[0]) if cands else None
    if obj is None and os.path.exists(mesh_ply):
        # TextureMesh needs a .mvs mesh; when only the .ply is written, carry the dense
        # cloud's measured colours onto the mesh instead of shipping a grey model.
        obj = colorize_mesh(mesh_ply, os.path.join(stage, 'scene_dense.ply'),
                            os.path.join(workdir, 'dense'), log)
    return {'obj': obj, 'mesh_scene': mesh_scene, 'mesh_ply': mesh_ply}


def colorize_mesh(mesh_ply, cloud_ply, out_base, log=print):
    """Move the measured colours of the dense cloud onto the mesh vertices."""
    import open3d as o3d
    from scipy.spatial import cKDTree
    t = time.time()
    pcd = o3d.io.read_point_cloud(cloud_ply)
    pts = np.asarray(pcd.points, dtype=np.float64)
    cols = np.asarray(pcd.colors, dtype=np.float64)
    if len(pts) == 0 or len(cols) != len(pts):
        raise RuntimeError('dense cloud carries no colours')
    mesh = o3d.io.read_triangle_mesh(mesh_ply)
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.triangles)
    if len(verts) == 0 or len(faces) == 0:
        raise RuntimeError('dense mesh is empty')
    _, idx = cKDTree(pts).query(verts, k=1, workers=-1)
    rgb8 = (np.clip(cols[idx], 0.0, 1.0) * 255).astype(np.uint8)
    mesh.vertex_colors = o3d.utility.Vector3dVector(rgb8.astype(np.float64) / 255.0)
    os.makedirs(out_base, exist_ok=True)
    obj = os.path.join(out_base, 'dense_mesh.obj')
    o3d.io.write_triangle_mesh(obj, mesh, write_vertex_colors=True)
    glb = os.path.join(out_base, 'dense_mesh.glb')
    try:
        import trimesh
        trimesh.Trimesh(vertices=verts, faces=faces, vertex_colors=rgb8,
                        process=False).export(glb)
    except Exception as e:
        log('glb export skipped: ' + repr(e))
    log(f'colour transfer {time.time() - t:.1f}s: {len(verts)} vertices, '
        f'{len(faces)} faces, colours from {len(pts)} dense points')
    return obj
