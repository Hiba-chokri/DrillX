from datetime import datetime, timezone, timedelta
from dataclasses import replace
from pathlib import Path
import pytest
from drillx.bootstrap import build_analytics_application
from drillx.domain.measurement import DrillingMeasurement
from drillx.domain.results import Status, HardnessResult
from drillx.application.analytics.hardness import HardnessProcessor
from drillx.application.analytics.features import derived
from drillx.application.context import ProcessingContext
CONFIG=Path(__file__).resolve().parents[1]/'config'

def sample(app):
    p={d.id:1 for d in app.parameters.definitions()}
    p.update(penetration_rate=2.7,rotation=940,thrust=27.4,torque=297,fluid_return=72,fuel_consumption=23.1)
    return DrillingMeasurement('1','DEMO','A',0,.5,datetime.now(timezone.utc),p)

def test_formula():
    app=build_analytics_application(CONFIG); c,_=app.execute(sample(app)); r=c.results['hardness']
    assert r.ucs_mpa==pytest.approx(191.6,abs=.1)
    assert r.hardness_class=='Très dure'
    assert c.features['fluid_loss_pct']==28
    assert c.features['penetration_mm_per_rev']==pytest.approx(2.7*1000/60/940)
    assert c.features['rotary_power_kw']==pytest.approx(29.235,abs=.01)

@pytest.mark.parametrize('key,value',[('penetration_rate',0),('rotation',0),('thrust',-1),('torque',0)])
def test_invalid_operating_state(key,value):
    app=build_analytics_application(CONFIG); m=sample(app)
    c,_=app.execute(replace(m,parameters={**m.parameters,key:value}))
    assert c.results['hardness'].status==Status.UNAVAILABLE and 'ucs_mpa' not in c.features

def test_unknown_machine():
    app=build_analytics_application(CONFIG); c,_=app.execute(replace(sample(app),machine_id='OTHER'))
    assert c.results['hardness'].reason=='machine_geometry_not_configured'

def test_causal_history():
    app=build_analytics_application(CONFIG); m=sample(app)
    app.execute(m); app.execute(replace(m,borehole_id='B'))
    app.execute(replace(m,measurement_id='future',depth_from=2,depth_to=2.5,timestamp=m.timestamp+timedelta(seconds=10)))
    c,_=app.execute(replace(m,measurement_id='2',depth_from=.5,depth_to=1,timestamp=m.timestamp+timedelta(seconds=1)))
    assert c.features['history_count']==1 and c.features['torque_prior_mean']==297
    c,_=app.execute(replace(m,measurement_id='3',depth_from=4,depth_to=4.5,timestamp=m.timestamp+timedelta(seconds=2)))
    assert c.features['history_count']==0

def test_strategy_extension():
    class Fake:
        def estimate(self, context): return HardnessResult(Status.AVAILABLE,ucs_mpa=42)
    app=build_analytics_application(CONFIG)
    c=HardnessProcessor(Fake()).process(ProcessingContext(sample(app)))
    assert c.features['ucs_mpa']==42

def test_missing_ratios():
    assert derived({'penetration_rate':0,'rotation':0,'fluid_return':101})=={}
