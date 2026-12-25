"""One mesh, every file he asked for.

Each format is written from the same mesh, so nothing drifts between them. Colour survives
where the format can carry it; the geometry-only formats are marked as such in the result
and in the README, so nobody has to guess why an STL looks grey.

.blend and .fbx go through Blender itself (the bpy module), so a .blend is a real Blender
scene with a named object and a material, not a renamed file. If bpy is missing, those two
are skipped with a plain sentence instead of a fake file.
"""
import os

# formats that keep the texture/colour, and those that are geometry only
COLOUR_FORMATS = ('glb', 'obj', 'fbx', 'ply', 'blend', '3mf')
GEOMETRY_ONLY = ('stl',)
ALL_FORMATS = ('stl', 'glb', 'obj', 'ply', 'fbx', '3mf', 'blend')
DEFAULT_FORMATS = ('stl', 'glb', 'blend')


def parse_formats(value):
    if not value:
        return list(DEFAULT_FORMATS)
    if isinstance(value, (list, tuple)):
        items = list(value)
    else:
        items = str(value).replace(';', ',').split(',')
    out = []
    for item in items:
        f = item.strip().lower().lstrip('.')
        if not f:
            continue
        if f == 'blend':
            f = 'blend'
        if f not in ALL_FORMATS:
            raise ValueError('unknown format %r; pick from %s' % (item, ', '.join(ALL_FORMATS)))
        if f not in out:
            out.append(f)
    return out


def _bpy():
    try:
        import bpy
        return bpy
    except Exception as e:
        return e


def _build_scene(mesh, name, texture_png=None, log=print):
    """Put the mesh in a fresh Blender scene with a material, ready to save or export."""
    bpy = _bpy()
    if not hasattr(bpy, 'ops'):
        raise RuntimeError('bpy is not available: %r' % (bpy,))
    import numpy as np
    bpy.ops.wm.read_factory_settings(use_empty=True)
    verts = [tuple(map(float, v)) for v in np.asarray(mesh.vertices)]
    faces = [tuple(map(int, f)) for f in np.asarray(mesh.faces)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    mat = bpy.data.materials.new(name + '_material')
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if texture_png and os.path.exists(texture_png):
        try:
            img = bpy.data.images.load(texture_png)
            tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
            tex.image = img
            if bsdf is not None:
                mat.node_tree.links.new(bsdf.inputs['Base Color'], tex.outputs['Color'])
        except Exception as e:
            log('blend: texture not wired (%r)' % (e,))
    me.materials.append(mat)
    try:
        # Pack the texture into the .blend so the file travels on its own.
        bpy.ops.file.pack_all()
    except Exception as e:
        log('blend: could not pack the texture (%r)' % (e,))
    return obj


def _write_blender(mesh, path, name, texture_png=None, log=print):
    """A genuine .blend: one named object, one material, texture wired if there is one."""
    bpy = _bpy()
    if not hasattr(bpy, 'ops'):
        raise RuntimeError('bpy is not available: %r' % (bpy,))
    _build_scene(mesh, name, texture_png=texture_png, log=log)
    bpy.ops.wm.save_as_mainfile(filepath=path)
    if not os.path.exists(path):
        raise RuntimeError('Blender reported a save but wrote no file')
    return path


def _write_fbx(mesh, path, name, texture_png=None, log=print):
    """FBX straight from the scene. It must never touch the .blend output file."""
    bpy = _bpy()
    if not hasattr(bpy, 'ops'):
        raise RuntimeError('bpy is not available: %r' % (bpy,))
    _build_scene(mesh, name, texture_png=texture_png, log=log)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=False)
    if not os.path.exists(path):
        raise RuntimeError('Blender reported an FBX export but wrote no file')
    return path


def export_all(mesh, outdir, name, formats=None, texture_png=None, textured_mesh=None,
               size_mm=100.0, log=print):
    """Write every requested format from one mesh. Returns a dict of what was written.

    mesh: the geometry with vertex colours (used for STL, PLY, 3MF, BLEND, FBX).
    textured_mesh: the UV-mapped mesh for GLB and OBJ, so colour travels with the file.
    """
    import trimesh
    formats = parse_formats(formats)
    os.makedirs(outdir, exist_ok=True)
    written, skipped = {}, {}

    stl_mesh = mesh.copy()
    ext = float(max(stl_mesh.extents)) if len(stl_mesh.vertices) else 0.0
    scale = (size_mm / ext) if ext > 0 else 1.0

    for fmt in formats:
        path = os.path.join(outdir, '%s.%s' % (name, fmt))
        try:
            if fmt == 'stl':
                m = stl_mesh.copy()
                m.apply_scale(scale)
                m.export(path)
            elif fmt == 'ply':
                mesh.export(path)
            elif fmt == '3mf':
                target = textured_mesh if textured_mesh is not None else mesh
                target.export(path)
            elif fmt == 'glb':
                (textured_mesh if textured_mesh is not None else mesh).export(path)
            elif fmt == 'obj':
                target = textured_mesh if textured_mesh is not None else mesh
                target.export(path)
            elif fmt == 'blend':
                _write_blender(mesh, path, name, texture_png=texture_png, log=log)
            elif fmt == 'fbx':
                _write_fbx(mesh, path, name, texture_png=texture_png, log=log)
        except Exception as e:
            skipped[fmt] = str(e)[:200]
            log('export %s skipped: %s' % (fmt, str(e)[:200]))
            continue
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size > 0:
            written[fmt] = path
        else:
            skipped[fmt] = 'no file written'
    return {'written': written, 'skipped': skipped,
            'colour': [f for f in written if f in COLOUR_FORMATS],
            'geometry_only': [f for f in written if f in GEOMETRY_ONLY]}
