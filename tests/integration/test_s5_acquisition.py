import copy
import csv
import math
from pathlib import Path
import struct
import unittest

from drillx.parser import DataError, attach_spectra, parse_csv, parse_tfd
from drillx.processing import process

ROOT = Path(__file__).resolve().parents[2]


class SampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'source/S5_UP.tfd').read_bytes()
        cls.data = parse_tfd(cls.source, 'S5_UP.tfd')
        cls.csv_data = parse_csv((ROOT / 'source/S5_measurements.csv').read_bytes(), 'S5_measurements.csv')

    def test_every_measurement_matches_reference_csv(self):
        self.assertEqual(len(self.data['raw']), 460)
        for actual, expected in zip(self.data['raw'], self.csv_data['raw']):
            self.assertEqual(actual.keys(), expected.keys())
            for key in actual:
                if isinstance(expected[key], float):
                    self.assertAlmostEqual(actual[key], expected[key], places=9, msg=f'{actual["sample"]}: {key}')
                else:
                    self.assertEqual(actual[key], expected[key], f'{actual["sample"]}: {key}')
        first = self.data['raw'][0]
        self.assertAlmostEqual(first['K_pct'], .9914773965)
        self.assertAlmostEqual(first['U_ppm'], 7.4613939285)
        self.assertIsNone(first['GR_API'])
        self.assertAlmostEqual(first['depth_m'], 22.9162521362)

    def test_all_spectra_match_csvs_exactly(self):
        for filename, key, prefix, format_code in [('S5_raw_spectrum.csv', 'spectra', 'ch_', 'H'),
                                                  ('S5_stabilized_spectrum.csv', 'stabilized', 'bin_', 'f')]:
            with (ROOT / 'source' / filename).open() as file:
                rows = list(csv.DictReader(file))
            for row in rows:
                actual = self.data[key][int(row['sample'])]
                expected = [float(row[f'{prefix}{i}']) for i in range(len(actual))]
                if format_code == 'H': expected = [int(v) for v in expected]
                self.assertEqual(struct.pack(f'<{len(actual)}{format_code}', *actual),
                                 struct.pack(f'<{len(expected)}{format_code}', *expected))
            self.assertEqual(len(rows), sum(r is not None for r in self.data[key]))
        self.assertIsNone(self.data['spectra'][0])

    def test_corrections_preserve_source_and_spectra(self):
        before = copy.deepcopy(self.data)
        rows, _, edits = process(self.data, {'smooth_m': .25, 'depth_shift': .3, 'despike': True},
                                 [{'sample': 20, 'field': 'U_ppm', 'value': 12.3, 'reason': 'Verified by operator'}])
        self.assertEqual(self.data, before)
        self.assertEqual(len(rows), 460)
        self.assertAlmostEqual(rows[0]['depth_m'], before['raw'][0]['depth_m']+.3)
        self.assertIsNone(rows[0]['GR_API'])
        self.assertTrue(rows[20]['manual'])
        self.assertEqual(edits[0]['original'], before['raw'][20]['U_ppm'])
        self.assertNotEqual(rows[50]['U_ppm'], before['raw'][50]['U_ppm'])

    def test_manual_edit_is_applied_without_filters(self):
        edits = [{'sample': 2, 'field': 'U_ppm', 'value': 12.3, 'reason': 'Operator check'}]
        rows, _, _ = process(self.data, {}, edits)
        self.assertEqual(rows[2]['U_ppm'], 12.3)
        self.assertEqual(self.data['raw'][2]['U_ppm'], self.csv_data['raw'][2]['U_ppm'])

    def test_invalid_inputs(self):
        for content in [b'', b'\xff'*1000, self.source[:10000], b'not a TFD'*30]:
            with self.assertRaises(DataError): parse_tfd(content, 'bad.tfd')
        for content in [b'', b'depth_m,K_pct\nhello,1', b'depth_m,stuff\n1,2',
                        b'sample,depth_m,K_pct\n0,1,2\n0,2,3']:
            with self.assertRaises(DataError): parse_csv(content, 'bad.csv')
        for options in [{'depth_shift': float('nan')}, {'smooth_m': -1}, {'despike': 'yes'}, {'chi2_limit': 0}]:
            with self.assertRaises(DataError): process(self.data, options)
        with self.assertRaises(DataError):
            process(self.data, {}, [{'sample': 2, 'field': 'U_ppm', 'value': 12, 'reason': ''}])

    def test_attach_spectra_validates_sample_and_depth(self):
        data = copy.deepcopy(self.csv_data)
        count = attach_spectra(data, (ROOT / 'source/S5_raw_spectrum.csv').read_bytes(), 'raw.csv')
        self.assertEqual(count, 459)
        self.assertEqual(data['spectra'], self.data['spectra'])
        with self.assertRaises(DataError):
            attach_spectra(data, b'sample,depth_m,ch_0\n1,99,2\n', 'bad.csv')
        with self.assertRaises(DataError):
            attach_spectra(data, b'sample,depth_m,ch_0\n1,22.86638069,2\n1,22.86638069,3', 'bad.csv')

    def test_smoothing_uses_metres_on_irregular_depths(self):
        data = parse_csv(b'depth_m,K_pct\n0,2\n0.05,4\n2,100\n', 'test.csv')
        rows, _, _ = process(data, {'smooth_m': .25})
        self.assertEqual([r['K_pct'] for r in rows], [3, 3, 100])

    def test_smoothing_does_not_invent_negative_values_from_roundoff(self):
        rows, _, _ = process(self.data, {'smooth_m': .25, 'despike': True})
        for row in rows:
            for field in ('K_pct', 'U_ppm', 'Th_ppm'):
                self.assertGreaterEqual(row[field], 0)
                self.assertNotIn(f'Negative {field}', row['qc_flags'])
        data = parse_csv(b'depth_m,K_pct\n0,0.1\n0.05,0.2\n0.1,0\n0.15,0\n0.2,0', 'test.csv')
        rows, _, _ = process(data, {'smooth_m': .1})
        self.assertEqual(rows[-1]['K_pct'], 0)
