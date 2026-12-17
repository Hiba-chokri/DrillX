import copy
import unittest

from Diagraphie.drillx.interpretation import analyse, configure
from Diagraphie.drillx.parser import DataError, parse_csv
from Diagraphie.drillx.processing import apply


def row(sample, depth, gr=10, uranium=1, flags=None):
    return {"sample": sample, "depth_m": depth, "GR_API": gr, "U_ppm": uranium, "qc_flags": flags or []}


class InterpretationTests(unittest.TestCase):
    def test_sustained_joint_peak_is_a_hypothesis_not_an_assay(self):
        rows = [row(i, i*.05, 100 if 8 <= i <= 14 else 10, 20 if 8 <= i <= 14 else 1) for i in range(30)]
        before = copy.deepcopy(rows)
        result, annotations = analyse(rows)
        self.assertEqual(rows, before)
        self.assertEqual(len(result['intervals']), 1)
        interval = result['intervals'][0]
        self.assertAlmostEqual(interval['top_m'], .375)
        self.assertAlmostEqual(interval['bottom_m'], .725)
        self.assertAlmostEqual(interval['thickness_m'], .35)
        self.assertFalse(interval['confirmed'])
        self.assertEqual(annotations[10]['phosphate_screening'], 'candidate')
        self.assertNotIn('phosphate_pct', annotations[10])

    def test_gamma_alone_and_flat_logs_do_not_identify_phosphate(self):
        rows = [row(i, i*.05, 100 if i > 20 else 10, 1) for i in range(30)]
        result, _ = analyse(rows)
        self.assertEqual(result['intervals'], [])
        self.assertEqual(analyse([row(i, i*.05) for i in range(30)])[0]['intervals'], [])

    def test_isolated_peak_is_visible_but_not_a_sustained_interval(self):
        rows = [row(i, i*.05, 100 if i == 10 else 10, 20 if i == 10 else 1) for i in range(30)]
        result, annotations = analyse(rows)
        self.assertEqual(result['intervals'], [])
        self.assertEqual(annotations[10]['phosphate_screening'], 'short_peak')

    def test_missing_qc_and_large_depth_gaps_break_intervals(self):
        rows = [row(i, i*.05, 100 if 8 <= i <= 14 else 10, 20 if 8 <= i <= 14 else 1) for i in range(30)]
        rows[11]['U_ppm'] = None
        result, annotations = analyse(rows)
        self.assertEqual(result['intervals'], [])
        self.assertEqual(annotations[11]['phosphate_screening'], 'unassessed')
        rows[11]['U_ppm'] = 20
        rows[11]['qc_flags'] = ['High Chi²']
        self.assertEqual(analyse(rows)[0]['intervals'], [])
        self.assertEqual(len(analyse(rows, {'exclude_flagged': False})[0]['intervals']), 1)
        rows[11]['qc_flags'] = []
        for entry in rows[11:]:
            entry['depth_m'] += 5
        self.assertEqual(analyse(rows)[0]['intervals'], [])

    def test_rule_changes_preserve_originals_and_follow_processing(self):
        data = parse_csv(b'depth_m,GR_API,K_pct,U_ppm,Th_ppm\n0,10,1,1,1\n0.05,10,1,1,1\n0.1,100,1,20,1\n0.15,100,1,20,1\n0.2,10,1,1,1', 'example.csv')
        original = copy.deepcopy(data['raw'])
        apply(data)
        configure(data, {'percentile': 60, 'min_thickness_m': .05})
        previous = data['interpretation']['intervals'][0]['top_m']
        apply(data, {'depth_shift': .5})
        self.assertEqual(data['raw'], original)
        self.assertEqual(data['interpretation']['settings']['percentile'], 60)
        self.assertAlmostEqual(data['interpretation']['intervals'][0]['top_m'], previous+.5)
        self.assertEqual(data['interpretation']['processing_revision'], 2)
        self.assertEqual(len(data['interpretation_history']), 1)

    def test_invalid_settings_and_missing_channels(self):
        for values in ({'percentile': 0}, {'percentile': float('nan')}, {'min_thickness_m': -1}, {'exclude_flagged': 1}, []):
            with self.assertRaises(DataError): analyse([], values)
        result, annotations = analyse([row(0, 0, None, None)])
        self.assertEqual(result['eligible_samples'], 0)
        self.assertIsNone(result['thresholds']['GR_API'])
        self.assertEqual(annotations[0]['phosphate_screening'], 'unassessed')


if __name__ == '__main__':
    unittest.main()
