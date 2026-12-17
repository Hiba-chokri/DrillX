"""Read-only layer presentation; preserves all individual model predictions."""
from collections import Counter

from . import units
from .parser import DataError


def summarize(dataset, application):
    saved = units.view(dataset)
    if saved['generated_at'] and not saved['stale']:
        intervals = saved['units']
        source = 'saved'
    else:
        try:
            boundaries, coverage, _ = units.detect(dataset, saved['settings'])
            intervals = units.build_units(dataset, boundaries, coverage, saved['settings'])
        except DataError as error:
            return {'source': 'unavailable', 'units': [], 'message': str(error)}
        source = 'automatic_preview'
    result = []
    for i, interval in enumerate(intervals):
        last = i == len(intervals)-1 or intervals[i+1]['block'] != interval['block']
        rows = [r for r in application['rows'] if interval['top_m'] <= r['depth_m']
                and (r['depth_m'] <= interval['bottom_m'] if last else r['depth_m'] < interval['bottom_m'])]
        counts = Counter(r['predicted_lithology'] for r in rows
                         if r.get('lithology_status') == 'predicted' and r.get('predicted_lithology'))
        assigned = sum(counts.values())
        dominant, count = counts.most_common(1)[0] if counts else (None, 0)
        # Unknown/QC-excluded measurements remain in the denominator. One valid
        # prediction cannot name a mostly unclassified layer.
        majority = count > len(rows)/2
        result.append({key: interval[key] for key in ('number', 'block', 'top_m', 'bottom_m', 'thickness_m')} | {
            'reading_count': len(rows), 'predicted_count': assigned,
            'coverage': assigned/len(rows) if rows else 0,
            'lithology': dominant if majority else None,
            'status': 'majority' if majority else 'variable' if assigned > len(rows)/2 else 'undetermined',
            'class_counts': dict(counts)})
    return {'source': source, 'units': result, 'settings': saved['settings'],
            'message': 'Limites de Geological units ; lithologie affichée seulement si elle représente plus de la moitié de toutes les mesures de l’unité.'}
