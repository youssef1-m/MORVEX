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
    # Full image resolution, more views fused per point, and speckle removal: the surface
    # OpenMVS gave us at its defaults was a perforated shell.
    _run([exe('DensifyPointCloud'), '-t', str(threads),
          '--resolution-level', '0', '--number-views-fuse', '4',
          scene], log, cwd=stage)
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
                            os.path.join(workdir, 'dense'), log,
                            roi_points=sparse_points(sparse_model, log))
    return {'obj': obj, 'mesh_scene': mesh_scene, 'mesh_ply': mesh_ply}


def sparse_points(sparse_model, log=print):
    """The measured sparse cloud: its extent is the object's region of interest."""
    try:
        import pycolmap
        rec = pycolmap.Reconstruction(sparse_model)
        pts = np.array([p.xyz for p in rec.points3D.values()], dtype=np.float64)
        log(f'roi: {len(pts)} sparse points define the object box')
        return pts
    except Exception as e:
        log('roi unavailable: ' + repr(e))
        return None


def colorize_mesh(mesh_ply, cloud_ply, out_base, log=print, roi_points=None):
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
    if roi_points is not None and len(roi_points) > 100:
        # Keep only the surface that sits inside the measured object box, so background
        # walls and stray sheets do not travel into the export.
        lo = roi_points.min(0)
        hi = roi_points.max(0)
        pad = 0.10 * max(float((hi - lo).max()), 1e-6)
        lo, hi = lo - pad, hi + pad
        cen = verts[faces].mean(axis=1)
        inside = np.all((cen >= lo) & (cen <= hi), axis=1)
        before = len(faces)
        faces = faces[inside]
        used = np.unique(faces)
        remap = np.full(len(verts), -1, dtype=np.int64)
        remap[used] = np.arange(len(used))
        verts = verts[used]
        faces = remap[faces]
        log(f'roi trim: kept {len(faces)} of {before} faces inside the object box')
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



def mesh_report(path, log=print):
    """What actually came out of a multi-photo run, in words a person can act on.

    Photogrammetry reconstructs the surface it can see, so the result is usually an open
    shell: excellent for a scan, not printable without repair. Saying that plainly is more
    useful than reporting "success".
    """
    import trimesh
    out = {}
    try:
        m = trimesh.load(path, force='mesh', process=False)
        faces = int(len(m.faces))
        watertight = bool(m.is_watertight)
        comps = len(m.split(only_watertight=False))
        out = {'faces': faces, 'watertight': watertight, 'components': comps,
               'bbox_mm': [round(float(x), 1) for x in m.extents]}
        if faces == 0:
            out['verdict'] = ('nothing was reconstructed: the photos did not agree on a surface. '
                              'Try more overlap and a matte object.')
        elif watertight:
            out['verdict'] = ('a closed solid: %d faces, watertight, ready to slice.' % faces)
        else:
            out['verdict'] = ('an open surface: %d faces in %d piece(s), not watertight. This is '
                              'what photogrammetry of a visible surface gives you; repair it in a '
                              'slicer before printing, or add photos of the sides you cannot see.'
                              % (faces, comps))
    except Exception as e:
        out = {'verdict': 'could not read the result mesh: %s' % str(e)[:120]}
    log('multi-photo result: ' + out.get('verdict', ''))
    return out


def reconstruct(images, outdir, max_image_size=1600, poisson_depth=9, log=print,
                openmvs_dir=None, dense='auto'):
    """Several photos of one object -> one mesh.

    dense: 'auto' tries OpenMVS (real dense CPU reconstruction) and falls back to a
    Poisson surface over the sparse SfM points. The result always says which one ran;
    there is no silent downgrade.
    """
    os.makedirs(outdir, exist_ok=True)
    ws, img_dir, names = prepare_workspace(images, outdir)
    sparse = run_sfm(ws, img_dir, names, max_image_size=max_image_size, log=log)
    if sparse is None:
        raise RuntimeError('structure-from-motion failed: no camera poses. '
                           'This usually means too few overlapping photos.')
    out = {'views': len(images), 'workspace': ws}
    bindir = openmvs_bin(openmvs_dir)
    if dense in ('auto', 'openmvs') and bindir:
        try:
            r = run_openmvs(ws, bindir, os.path.join(outdir, 'openmvs'), log=log,
                            sparse_model=sparse)
            if r.get('obj') and os.path.exists(r['obj']):
                out.update({'engine': 'openmvs-dense', 'obj': r['obj']})
                out.update(mesh_report(r['obj'], log=log))
                return out
            raise RuntimeError('OpenMVS produced no OBJ')
        except Exception as e:
            if dense == 'openmvs':
                raise
            log('OpenMVS failed, falling back to sparse Poisson: ' + repr(e))
    elif dense == 'openmvs':
        raise RuntimeError('OpenMVS binaries not found at ' + str(openmvs_dir))
    # fallback: coarse but real geometry from the measured sparse points
    import pycolmap
    rec = pycolmap.Reconstruction(sparse)
    pts = np.array([p.xyz for p in rec.points3D.values()], dtype=np.float64)
    log(f'sparse fallback: {len(pts)} measured points')
    ply = os.path.join(outdir, 'sparse.ply')
    with open(ply, 'w') as f:
        f.write('ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\n'
                'property float y\nproperty float z\nend_header\n' % len(pts))
        for p in pts:
            f.write('%.6f %.6f %.6f\n' % tuple(p))
    stl = poisson_mesh(ply, os.path.join(outdir, 'multiview_sparse.ply'),
                       depth=poisson_depth, log=log)
    out.update({'engine': 'poisson-sparse', 'stl': stl, 'ply': ply})
    out.update(mesh_report(stl, log=log))
    out['verdict'] = ('coarse fallback, not photogrammetry: ' + out.get('verdict', ''))
    return out
