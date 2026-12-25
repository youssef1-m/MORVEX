"""Tripo provider: the online quality option.

MORVEX is local and offline by default. This module is the other path: it sends the
photos to Tripo's API, which returns a model far better than a CPU pipeline can make
from one photo, and costs money per generation. It only runs when the user switches the
provider to Tripo and has pasted his own API key.

The key is his. It is stored in a local config file next to the app, is never printed,
never logged, never written into any output file, and is only ever sent in the
Authorization header to the Tripo API host. Downloads of the finished model use the
signed URL Tripo returns and carry no key.
"""
import json
import mimetypes
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = os.environ.get('TRIPO_BASE_URL', 'https://openapi.tripo3d.ai/v3')
KEY_HOST = urllib.parse.urlparse(BASE).hostname or 'openapi.tripo3d.ai'
DEFAULT_MODEL = 'v3.5-20261108'
MODEL_LABEL = {'v3.5-20261108': 'H3.5', 'v3.1-20260211': 'H3.1', 'v3.0-20250812': 'H3.0'}

HERE = os.path.dirname(os.path.abspath(__file__))


class TripoError(Exception):
    """A failure with a sentence a person can read. Never contains the key."""

    def __init__(self, message, kind='failed'):
        super().__init__(message)
        self.kind = kind


def config_path():
    override = os.environ.get('MORVEX_CONFIG')
    if override:
        return override
    return os.path.join(os.path.dirname(HERE), 'config', 'settings.json')


def load_settings():
    path = config_path()
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, sort_keys=True)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def get_key():
    """His key, from the local config or the environment. Never logged."""
    key = os.environ.get('TRIPO_API_KEY')
    if key:
        return key.strip()
    return str(load_settings().get('tripo_api_key', '') or '').strip()


def set_key(key):
    data = load_settings()
    key = (key or '').strip()
    if key:
        data['tripo_api_key'] = key
    else:
        data.pop('tripo_api_key', None)
    save_settings(data)


def key_hint(key=None):
    """A safe way to show which key is loaded: last four characters only."""
    key = get_key() if key is None else key
    if not key:
        return 'no key'
    return 'key ending ' + key[-4:]


# ---------------------------------------------------------------- http plumbing

def _request(url, data=None, headers=None, method=None, timeout=60, opener=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except urllib.error.URLError as e:
        raise TripoError('Cannot reach Tripo. Check the internet connection. '
                         '(%s)' % (getattr(e, 'reason', e),), kind='offline')


def _api_json(method, path, payload=None, key=None, timeout=60):
    key = key if key is not None else get_key()
    if not key:
        raise TripoError('No Tripo API key yet. Open Settings and paste your key, '
                         'or keep the provider on Local.', kind='no_key')
    url = BASE.rstrip('/') + path
    body = None
    headers = {'Authorization': 'Bearer ' + key, 'Accept': 'application/json'}
    if payload is not None:
        body = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    status, raw = _request(url, data=body, headers=headers, method=method, timeout=timeout)
    return _decode(status, raw)


def _decode(status, raw):
    try:
        data = json.loads(raw.decode('utf-8', 'replace') or '{}')
    except ValueError:
        data = {}
    if status in (401, 403):
        raise TripoError('Tripo rejected the API key. Check the key in Settings.', kind='auth')
    if status == 402:
        raise TripoError('Tripo says the account has no credits left. Top up on '
                         'tripo3d.ai, or switch the provider back to Local.', kind='credits')
    if status == 429:
        raise TripoError('Tripo is rate-limiting this key. Wait a minute and try again.',
                         kind='rate')
    if status >= 400:
        msg = data.get('message') or data.get('error_message') or ''
        code = data.get('code')
        raise TripoError('Tripo returned HTTP %d%s%s' % (
            status, ' code %s' % code if code else '', ': ' + msg if msg else ''),
            kind='http')
    if isinstance(data, dict) and data.get('code') not in (None, 0):
        msg = data.get('message') or data.get('error_message') or ''
        code = data.get('code')
        if code in (2006,):
            raise TripoError('That file or task has expired on Tripo\'s side. Try again.',
                             kind='expired')
        raise TripoError('Tripo refused the request%s%s' % (
            ' with code %s' % code if code else '', ': ' + msg if msg else ''),
            kind='api')
    return data.get('data', data) if isinstance(data, dict) else data


def upload_file(path, key=None, timeout=180):
    """POST /files as multipart and return the file_token."""
    key = key if key is not None else get_key()
    if not key:
        raise TripoError('No Tripo API key yet. Open Settings and paste your key.',
                         kind='no_key')
    if not os.path.exists(path):
        raise TripoError('Photo not found: %s' % os.path.basename(path), kind='input')
    if os.path.getsize(path) > 20 * 1024 * 1024:
        raise TripoError('That photo is over Tripo\'s 20 MB upload limit.', kind='input')
    boundary = '----morvex' + uuid.uuid4().hex
    name = os.path.basename(path)
    ctype = mimetypes.guess_type(name)[0] or 'application/octet-stream'
    with open(path, 'rb') as f:
        blob = f.read()
    body = b''.join([
        ('--%s\r\n' % boundary).encode(),
        ('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % name).encode(),
        ('Content-Type: %s\r\n\r\n' % ctype).encode(),
        blob,
        ('\r\n--%s--\r\n' % boundary).encode(),
    ])
    headers = {
        'Authorization': 'Bearer ' + key,
        'Content-Type': 'multipart/form-data; boundary=' + boundary,
        'Accept': 'application/json',
    }
    status, raw = _request(BASE.rstrip('/') + '/files', data=body, headers=headers,
                           method='POST', timeout=timeout)
    data = _decode(status, raw)
    token = (data or {}).get('file_token')
    if not token:
        raise TripoError('Tripo accepted the upload but returned no file token.', kind='api')
    return token


def create_single(token, model=DEFAULT_MODEL, key=None):
    data = _api_json('POST', '/generation/image-to-model',
                     {'input': token, 'model': model}, key=key)
    return _task_id(data)


def create_multiview(tokens, model=DEFAULT_MODEL, key=None):
    """tokens: dict with any of front/left/back/right -> file_token. Front is required."""
    order = [v for v in ('front', 'left', 'back', 'right') if tokens.get(v)]
    if 'front' not in order or len(order) < 2:
        raise TripoError('Multiview needs a front photo and at least one more view.',
                         kind='input')
    inputs = [{view: tokens[view]} for view in order]
    data = _api_json('POST', '/generation/multiview-to-model',
                     {'inputs': inputs, 'model': model}, key=key)
    return _task_id(data)


def _task_id(data):
    task_id = (data or {}).get('task_id')
    if not task_id:
        raise TripoError('Tripo did not return a task id.', kind='api')
    return task_id


def get_task(task_id, key=None):
    return _api_json('GET', '/tasks/' + urllib.parse.quote(str(task_id)), key=key)


def poll(task_id, timeout=900, interval=3.0, on_progress=None, key=None, sleep=time.sleep):
    """Poll until the task is terminal. Returns the task data on success."""
    started = time.time()
    last = -1
    while True:
        data = get_task(task_id, key=key) or {}
        status = str(data.get('status') or '').lower()
        progress = data.get('progress')
        if on_progress and isinstance(progress, int) and progress != last:
            last = progress
            on_progress(progress)
        if status == 'success':
            return data
        if status in ('failed', 'cancelled', 'banned', 'expired'):
            msg = data.get('error_message') or data.get('message') or ''
            code = data.get('error_code')
            raise TripoError('Tripo could not build this model%s%s' % (
                ' (code %s)' % code if code else '', ': ' + msg if msg else '.'),
                kind='task_failed')
        if time.time() - started > timeout:
            raise TripoError('Tripo did not finish within %d minutes. The task may still '
                             'complete on their side; the task id is %s.' % (timeout // 60, task_id),
                             kind='timeout')
        sleep(interval)


def download(url, out_path, timeout=300):
    """Download the finished model. The signed URL needs no key and gets none."""
    if not url:
        raise TripoError('Tripo reported success but gave no model URL.', kind='api')
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        raise TripoError('Refusing to download from a non-web URL.', kind='api')
    os.makedirs(os.path.dirname(out_path) or '.', exist_ok=True)
    status, raw = _request(url, headers={'Accept': '*/*'}, timeout=timeout)
    if status >= 400:
        raise TripoError('Could not download the finished model (HTTP %d). Signed links '
                         'expire; try again to get a fresh one.' % status, kind='download')
    with open(out_path, 'wb') as f:
        f.write(raw)
    if os.path.getsize(out_path) < 128:
        raise TripoError('The downloaded model is empty.', kind='download')
    return out_path


def convert(glb_path, outdir, name='model'):
    """GLB -> OBJ + STL so he gets print-ready files, locally, with no upload."""
    import trimesh
    os.makedirs(outdir, exist_ok=True)
    scene = trimesh.load(glb_path, process=False)
    if isinstance(scene, trimesh.Scene):
        meshes = [g for g in scene.geometry.values() if hasattr(g, 'faces')]
        if not meshes:
            raise TripoError('The downloaded file contains no mesh.', kind='download')
        mesh = trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]
    else:
        mesh = scene
    if mesh.faces is None or len(mesh.faces) == 0:
        raise TripoError('The downloaded file contains no faces.', kind='download')
    obj = os.path.join(outdir, name + '.obj')
    stl = os.path.join(outdir, name + '_print_100mm.stl')
    mesh.export(obj)
    try:
        mesh.export(stl)
    except Exception:
        stl = None
    return {'obj': obj, 'stl': stl, 'faces': int(len(mesh.faces)),
            'vertices': int(len(mesh.vertices))}


def note_path(outdir):
    return os.path.join(outdir, 'engine.txt')


def write_note(outdir, lines):
    """A sidecar so a model on disk always says which engine made it."""
    os.makedirs(outdir, exist_ok=True)
    with open(note_path(outdir), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return note_path(outdir)


def generate_single(image_path, outdir, model=DEFAULT_MODEL, key=None, log=print,
                    on_progress=None, poll_timeout=900):
    """One photo in, one model out. Returns the same shape the local pipeline returns."""
    os.makedirs(outdir, exist_ok=True)
    log('Tripo: uploading %s' % os.path.basename(image_path))
    token = upload_file(image_path, key=key)
    log('Tripo: creating the model task')
    task_id = create_single(token, model=model, key=key)
    log('Tripo: task %s, waiting' % task_id)
    data = poll(task_id, timeout=poll_timeout, key=key, on_progress=on_progress)
    url = ((data.get('output') or {}).get('model_url')) or ''
    glb = download(url, os.path.join(outdir, 'tripo_model.glb'))
    res = convert(glb, outdir, name='tripo_model')
    label = MODEL_LABEL.get(model, model)
    res.update({'engine': 'tripo-' + label, 'provider': 'tripo', 'glb': glb,
                'task_id': task_id})
    write_note(outdir, [
        'Engine: Tripo %s (online, paid per generation)' % label,
        'Task: %s' % task_id,
        'Model version: %s' % model,
        'Faces: %d, vertices: %d' % (res['faces'], res['vertices']),
        'Made by MORVEX %s' % _version(),
    ])
    return res


def generate_multiview(images, outdir, model=DEFAULT_MODEL, key=None, log=print,
                       on_progress=None, poll_timeout=900):
    """Up to four photos (front, left, back, right) -> one model."""
    if isinstance(images, (list, tuple)):
        views = list(images)
        mapping = dict(zip(('front', 'left', 'back', 'right'), views))
    else:
        mapping = dict(images)
    mapping = {k: v for k, v in mapping.items() if v}
    if not mapping:
        raise TripoError('No photos given.', kind='input')
    os.makedirs(outdir, exist_ok=True)
    tokens = {}
    for view, path in mapping.items():
        log('Tripo: uploading %s view' % view)
        tokens[view] = upload_file(path, key=key)
    task_id = create_multiview(tokens, model=model, key=key)
    log('Tripo: task %s, waiting' % task_id)
    data = poll(task_id, timeout=poll_timeout, key=key, on_progress=on_progress)
    url = ((data.get('output') or {}).get('model_url')) or ''
    glb = download(url, os.path.join(outdir, 'tripo_model.glb'))
    res = convert(glb, outdir, name='tripo_model')
    label = MODEL_LABEL.get(model, model)
    res.update({'engine': 'tripo-' + label + '-multiview', 'provider': 'tripo',
                'glb': glb, 'task_id': task_id, 'views': len(tokens)})
    write_note(outdir, [
        'Engine: Tripo %s multiview (online, paid per generation)' % label,
        'Task: %s' % task_id,
        'Model version: %s' % model,
        'Views: %s' % ', '.join(sorted(tokens)),
        'Faces: %d, vertices: %d' % (res['faces'], res['vertices']),
        'Made by MORVEX %s' % _version(),
    ])
    return res


def _version():
    try:
        from version import VERSION
        return VERSION
    except Exception:
        return '?'
