"""Tests for the Tripo provider. No network, no key, nothing spent.

Everything goes through tripo._request, so a fake transport stands in for Tripo and we
can prove the real logic: upload, create, poll, download, convert, and each honest
failure mode. Run with:  python -m unittest discover -s tests
"""
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'app'))

import tripo  # noqa: E402

KEY = 'tsk_test_do_not_leak_9f8e7d'


def make_glb(path):
    import trimesh
    trimesh.creation.icosphere(subdivisions=2, radius=1.0).export(path)
    return path


class FakeTripo:
    """Stands in for the network. Records every call it receives."""

    def __init__(self, statuses=('queued', 'running', 'success'), model_url=None):
        self.calls = []
        self.statuses = list(statuses)
        self.model_url = model_url
        self.files = {}
        self.created = []

    def __call__(self, url, data=None, headers=None, method=None, timeout=60, opener=None):
        self.calls.append({'url': url, 'method': method, 'headers': dict(headers or {}),
                           'data': data})
        if url.endswith('/files'):
            return 200, json.dumps({'code': 0, 'data': {'file_token': 'file_abc'}}).encode()
        if url.endswith('/generation/image-to-model'):
            payload = json.loads((data or b'{}').decode())
            self.created.append(('single', payload))
            return 200, json.dumps({'code': 0, 'data': {'task_id': 'task-1'}}).encode()
        if url.endswith('/generation/multiview-to-model'):
            payload = json.loads((data or b'{}').decode())
            self.created.append(('multiview', payload))
            return 200, json.dumps({'code': 0, 'data': {'task_id': 'task-2'}}).encode()
        if '/tasks/' in url:
            status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            body = {'code': 0, 'data': {'task_id': 'task-1', 'status': status, 'progress': 50}}
            if status == 'success':
                body['data']['output'] = {'model_url': self.model_url or 'https://cdn.example/m.glb'}
            return 200, json.dumps(body).encode()
        if url.startswith('https://cdn.example'):
            return 200, self.files['glb']
        raise AssertionError('unexpected url ' + url)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        os.environ['MORVEX_CONFIG'] = os.path.join(self.dir, 'config', 'settings.json')
        self.glb = make_glb(os.path.join(self.dir, 'in.glb'))
        self.png = os.path.join(self.dir, 'photo.png')
        with open(self.png, 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + b'0' * 512)
        self.real_request = tripo._request

        def no_network(*a, **k):
            raise AssertionError('this test tried to use the network: ' + str(a[:1]))
        tripo._request = no_network

    def tearDown(self):
        tripo._request = self.real_request
        os.environ.pop('MORVEX_CONFIG', None)
        os.environ.pop('TRIPO_API_KEY', None)
        self.tmp.cleanup()

    def install(self, fake):
        if 'glb' not in fake.files:
            with open(self.glb, 'rb') as f:
                fake.files['glb'] = f.read()
        tripo._request = fake
        return fake


class HappyPath(Base):
    def test_single_image_end_to_end(self):
        fake = self.install(FakeTripo())
        logs = []
        out = tripo.generate_single(self.png, os.path.join(self.dir, 'out'), key=KEY,
                                    log=logs.append)
        self.assertEqual(out['provider'], 'tripo')
        self.assertEqual(out['engine'], 'tripo-H3.5')
        self.assertTrue(os.path.exists(out['obj']))
        self.assertTrue(os.path.exists(out['glb']))
        self.assertGreater(out['faces'], 0)
        kinds = [c[0] for c in fake.created]
        self.assertEqual(kinds, ['single'])
        self.assertEqual(fake.created[0][1]['input'], 'file_abc')
        self.assertEqual(fake.created[0][1]['model'], tripo.DEFAULT_MODEL)
        # the note says which engine made the file
        note = open(tripo.note_path(os.path.join(self.dir, 'out')), encoding='utf-8').read()
        self.assertIn('Tripo H3.5', note)
        self.assertIn('task-1', note)

    def test_multiview_end_to_end(self):
        fake = self.install(FakeTripo())
        photos = {}
        for view in ('front', 'left', 'back'):
            p = os.path.join(self.dir, view + '.png')
            with open(p, 'wb') as f:
                f.write(b'\x89PNG\r\n\x1a\n' + b'1' * 256)
            photos[view] = p
        out = tripo.generate_multiview(photos, os.path.join(self.dir, 'mv'), key=KEY,
                                       log=lambda m: None)
        self.assertEqual(out['engine'], 'tripo-H3.5-multiview')
        self.assertEqual(out['views'], 3)
        kind, payload = fake.created[0]
        self.assertEqual(kind, 'multiview')
        self.assertEqual([list(x)[0] for x in payload['inputs']], ['front', 'left', 'back'])

    def test_list_order_is_front_left_back_right(self):
        fake = self.install(FakeTripo())
        out = tripo.generate_multiview([self.png, self.png, self.png, self.png],
                                       os.path.join(self.dir, 'mv2'), key=KEY,
                                       log=lambda m: None)
        self.assertEqual(out['views'], 4)
        payload = fake.created[0][1]
        self.assertEqual([list(x)[0] for x in payload['inputs']],
                         ['front', 'left', 'back', 'right'])

    def test_progress_callback_sees_numbers(self):
        self.install(FakeTripo(statuses=('queued', 'running', 'success')))
        seen = []
        tripo.generate_single(self.png, os.path.join(self.dir, 'o2'), key=KEY,
                              log=lambda m: None, on_progress=seen.append)
        self.assertTrue(seen)


class Failures(Base):
    def test_no_key_is_a_plain_sentence(self):
        tripo._request = self.real_request
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.generate_single(self.png, os.path.join(self.dir, 'o'), log=lambda m: None)
        self.assertEqual(ctx.exception.kind, 'no_key')
        self.assertIn('Settings', str(ctx.exception))

    def test_out_of_credits(self):
        def fake(url, data=None, headers=None, method=None, timeout=60, opener=None):
            return 402, b'{"code": 3001, "message": "insufficient credits"}'
        tripo._request = fake
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                                  log=lambda m: None)
        self.assertEqual(ctx.exception.kind, 'credits')
        self.assertIn('credits', str(ctx.exception).lower())

    def test_bad_key(self):
        tripo._request = lambda *a, **k: (401, b'{"message":"bad token"}')
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.upload_file(self.png, key=KEY)
        self.assertEqual(ctx.exception.kind, 'auth')

    def test_task_failed_carries_their_reason(self):
        def fake(url, data=None, headers=None, method=None, timeout=60, opener=None):
            if url.endswith('/files'):
                return 200, b'{"code":0,"data":{"file_token":"file_abc"}}'
            if 'generation' in url:
                return 200, b'{"code":0,"data":{"task_id":"task-9"}}'
            return 200, json.dumps({'code': 0, 'data': {
                'status': 'failed', 'error_code': 1001,
                'error_message': 'subject not detected'}}).encode()
        tripo._request = fake
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                                  log=lambda m: None)
        self.assertEqual(ctx.exception.kind, 'task_failed')
        self.assertIn('subject not detected', str(ctx.exception))

    def test_offline(self):
        import urllib.error
        def fake(url, **k):
            raise tripo.TripoError('Cannot reach Tripo. Check the internet connection. (timed out)',
                                   kind='offline')
        tripo._request = fake
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                                  log=lambda m: None)
        self.assertEqual(ctx.exception.kind, 'offline')

    def test_timeout_names_the_task(self):
        def fake(url, data=None, headers=None, method=None, timeout=60, opener=None):
            if url.endswith('/files'):
                return 200, b'{"code":0,"data":{"file_token":"file_abc"}}'
            if 'generation' in url:
                return 200, b'{"code":0,"data":{"task_id":"task-77"}}'
            return 200, b'{"code":0,"data":{"status":"running"}}'
        tripo._request = fake
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                                  log=lambda m: None, poll_timeout=0)
        self.assertEqual(ctx.exception.kind, 'timeout')
        self.assertIn('task-77', str(ctx.exception))

    def test_multiview_needs_front(self):
        with self.assertRaises(tripo.TripoError) as ctx:
            tripo.create_multiview({'left': 'file_x', 'back': 'file_y'}, key=KEY)
        self.assertEqual(ctx.exception.kind, 'input')


class KeySafety(Base):
    def test_key_only_travels_to_the_api_host(self):
        fake = self.install(FakeTripo())
        tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                              log=lambda m: None)
        for call in fake.calls:
            has_key = KEY in json.dumps(call['headers'])
            host = call['url'].split('/')[2]
            if has_key:
                self.assertEqual(host, tripo.KEY_HOST,
                                 'the key was sent to ' + host)
            else:
                self.assertNotEqual(host, tripo.KEY_HOST,
                                    'a call to the API host went out without the key')

    def test_key_is_never_written_to_disk_or_logs(self):
        self.install(FakeTripo())
        logs = []
        out = tripo.generate_single(self.png, os.path.join(self.dir, 'o'), key=KEY,
                                    log=logs.append)
        tripo.set_key(KEY)
        # The settings file is the one place the key is meant to live; nothing else may
        # carry it, and that file must be private to the user.
        settings = os.path.join(self.dir, 'config', 'settings.json')
        self.assertIn(KEY, open(settings, encoding='utf-8').read())
        self.assertEqual(os.stat(settings).st_mode & 0o777, 0o600)
        note = tripo.note_path(os.path.join(self.dir, 'o'))
        self.assertNotIn(KEY, open(note, encoding='utf-8').read())
        for name in os.listdir(os.path.join(self.dir, 'o')):
            if name.endswith(('.txt', '.json')):
                text = open(os.path.join(self.dir, 'o', name), encoding='utf-8',
                            errors='replace').read()
                self.assertNotIn(KEY, text)
        self.assertNotIn(KEY, '\n'.join(logs))
        self.assertNotIn(KEY, str(out))

    def test_settings_roundtrip_and_hint(self):
        tripo.set_key('sk-abcdefgh1234')
        self.assertEqual(tripo.get_key(), 'sk-abcdefgh1234')
        self.assertEqual(tripo.key_hint(), 'key ending 1234')
        tripo.set_key('')
        self.assertEqual(tripo.get_key(), '')

    def test_download_refuses_non_web_urls(self):
        with self.assertRaises(tripo.TripoError):
            tripo.download('file:///etc/passwd', os.path.join(self.dir, 'x.glb'))


if __name__ == '__main__':
    unittest.main()
