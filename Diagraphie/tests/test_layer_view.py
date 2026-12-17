import copy
import unittest

from Diagraphie.drillx import layer_view, units
from Diagraphie.drillx.processing import apply
from Diagraphie.tests.test_units import stepped_data, request


def application(data):
    return {'rows': [dict(r, predicted_lithology='Calcaire', lithology_status='predicted')
                     for r in data['processed']]}


class LayerPresentationTests(unittest.TestCase):
    def test_automatic_layers_match_geological_units_without_changing_data(self):
        data = stepped_data(); app = application(data)
        before = copy.deepcopy((data, app))
        result = layer_view.summarize(data, app)
        self.assertEqual((data, app), before)
        self.assertEqual(result['source'], 'automatic_preview')
        expected = units.update(data, request(data, 'detect'))['units']
        self.assertEqual([(r['top_m'], r['bottom_m']) for r in result['units']],
                         [(r['top_m'], r['bottom_m']) for r in expected])
        self.assertEqual([r['reading_count'] for r in result['units']], [25]*4)
        self.assertTrue(all(r['lithology'] == 'Calcaire' for r in result['units']))

    def test_saved_manual_boundaries_are_reused_and_edge_sample_counted_once(self):
        data = stepped_data(); app = application(data)
        units.update(data, request(data, 'detect'))
        units.update(data, request(data, 'review', boundaries=[{'depth_m': 1.25}], reviewer='Test'))
        before = copy.deepcopy(data)
        result = layer_view.summarize(data, app)
        self.assertEqual(result['source'], 'saved')
        self.assertEqual([r['reading_count'] for r in result['units']], [25, 75])
        self.assertEqual(result['units'][0]['bottom_m'], 1.25)
        self.assertEqual(data, before)

    def test_unknown_readings_prevent_false_majority_and_ties_remain_variable(self):
        data = stepped_data(); app = application(data)
        for row in app['rows'][:25]:
            row.update(predicted_lithology=None, lithology_status='outside_training_range')
        app['rows'][0].update(predicted_lithology='Calcaire', lithology_status='predicted')
        first = layer_view.summarize(data, app)['units'][0]
        self.assertIsNone(first['lithology']); self.assertEqual(first['status'], 'undetermined')
        self.assertEqual(first['coverage'], 1/25)
        for row in app['rows'][:13]:
            row.update(predicted_lithology='Calcaire', lithology_status='predicted')
        self.assertEqual(layer_view.summarize(data, app)['units'][0]['lithology'], 'Calcaire')
        for i, row in enumerate(app['rows'][:25]):
            row.update(predicted_lithology=['Calcaire','Marne','Phosphorite'][i%3], lithology_status='predicted')
        first = layer_view.summarize(data, app)['units'][0]
        self.assertIsNone(first['lithology']); self.assertEqual(first['status'], 'variable')

    def test_gaps_and_stale_layers_are_not_bridged_or_silently_overwritten(self):
        data = stepped_data()
        for row in data['raw'][50:]: row['depth_m'] += 2
        apply(data)
        units.update(data, request(data, 'detect'))
        saved = copy.deepcopy(data['geological_units'])
        apply(data, {'depth_shift': .5})
        result = layer_view.summarize(data, application(data))
        self.assertEqual(result['source'], 'automatic_preview')
        self.assertEqual(data['geological_units'], saved)
        self.assertEqual(sum(r['reading_count'] for r in result['units']), 100)
        self.assertTrue(all(r['bottom_m'] <= 2.95 or r['top_m'] >= 5 for r in result['units']))
        self.assertAlmostEqual(result['units'][0]['top_m'], .5)

    def test_insufficient_gamma_does_not_break_prediction_presentation(self):
        data = stepped_data()
        for row in data['processed']: row['K_pct'] = None
        result = layer_view.summarize(data, application(data))
        self.assertEqual(result['source'], 'unavailable')
        self.assertEqual(result['units'], [])


if __name__ == '__main__': unittest.main()
