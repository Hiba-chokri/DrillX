import copy
import csv
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

from drillx.parser import attach_spectra
import server

ROOT = Path(__file__).resolve().parents[2]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.original_dir = server.DATA_DIR
        server.DATA_DIR = Path(cls.temp.name)
        cls.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()
        server.DATA_DIR = cls.original_dir
        cls.temp.cleanup()

    def request(self, path, body=None, method=None):
        return urlopen(Request(self.base+path, data=body, method=method), timeout=15)

    def test_complete_upload_correct_restore_and_export(self):
        source = (ROOT / 'source/S5_UP.tfd').read_bytes()
        response = self.request('/api/upload?filename=S5_UP.tfd', source)
        self.assertEqual(response.status, 201)
        data = json.load(response)
        path = '/api/datasets/'+data['id']
        request = {'options': {'depth_shift': .5, 'smooth_m': .25},
                   'edits': [{'sample': 1, 'field': 'K_pct', 'value': 2.5, 'reason': 'Operator check'}],
                   'metadata': {'hole_id': 'Verified_S5', 'run_id': 'UP'}}
        processed = json.load(self.request(path+'/process', json.dumps(request).encode()))
        self.assertEqual(len(processed['history']), 2)
        self.assertEqual(processed['spectra'], data['spectra'])
        restored = json.load(self.request(path))
        self.assertEqual(restored, processed)
        output = self.request(path+'/export/csv').read().decode()
        self.assertEqual(len(list(csv.DictReader(io.StringIO(output)))), 460)
        xyz = self.request(path+'/export/xyz?x=100&y=200&z=500').read().decode()
        xyz_rows = [line.split() for line in xyz.splitlines() if not line.startswith('#')]
        self.assertEqual(len(xyz_rows), 460)
        self.assertAlmostEqual(float(xyz_rows[0][2]), 500-processed['processed'][0]['depth_m'])
        self.assertEqual(len(xyz_rows[0]), 7)
        with zipfile.ZipFile(io.BytesIO(self.request(path+'/export/zip').read())) as archive:
            self.assertEqual(archive.read('source/original.tfd'), source)
            self.assertIn('raw_spectra.csv', archive.namelist())
            self.assertIn('stabilized_spectra.csv', archive.namelist())
            roundtrip = copy.deepcopy(data)
            attach_spectra(roundtrip, archive.read('raw_spectra.csv'), 'raw.csv')
            attach_spectra(roundtrip, archive.read('stabilized_spectra.csv'), 'stabilized.csv')
            self.assertEqual(roundtrip['spectra'], data['spectra'])
            self.assertEqual(roundtrip['stabilized'], data['stabilized'])
            history = json.loads(archive.read('processing_history.json'))
            self.assertEqual(history['edits'][0]['reason'], 'Operator check')
        reset = json.load(self.request(path+'/process', b'{"options":{},"edits":[]}'))
        self.assertEqual(reset['processed'][1]['K_pct'], data['raw'][1]['K_pct'])
        self.assertEqual(len(reset['history']), 3)
        with self.assertRaises(HTTPError) as error:
            self.request(path+'/export/xyz')
        self.assertEqual(error.exception.code, 400)

    def test_clear_upload_errors_and_origin_guard(self):
        with self.assertRaises(HTTPError) as error:
            self.request('/api/upload?filename=bad.tfd', b'\xff'*200)
        self.assertEqual(error.exception.code, 400)
        self.assertIn('filler', json.load(error.exception)['error'])
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(self.base+'/api/sample', data=b'', headers={'Origin':'https://example.com'}))
        self.assertEqual(error.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
