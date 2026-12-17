from datetime import datetime,timezone,timedelta
from pathlib import Path
from drillx.application.rules.operational import DecisionTracker,FaultRule
from drillx.application.context import ProcessingContext
from drillx.domain.measurement import DrillingMeasurement
from drillx.domain.results import LithologyResult,Status
from fastapi.testclient import TestClient
from drillx.presentation.api import create_app
import time
ROOT=Path(__file__).resolve().parents[1]
def test_endpoint_and_persistence():
 t=DecisionTracker([FaultRule('fluid',[['fluid_return','lt',40]],'inspect')],[dict(id='end',source_layers=['Phosphate meuble'],target_layers=['Calcaire'],confirmation_intervals=2,message='reached')]);now=datetime.now(timezone.utc)
 for i,label in enumerate(['Phosphate meuble','Calcaire','Calcaire','Calcaire']):
  c=ProcessingContext(DrillingMeasurement(str(i),'M','B',i*.5,(i+1)*.5,now+timedelta(seconds=i),{'fluid_return':10}));c.results['lithology']=LithologyResult(Status.AVAILABLE,candidates=(label,));r=t.evaluate(c)
  assert bool(r['geological_events'])==(i==2)
  assert r['machine_status']==('critical' if i>=2 else 'warning')
def test_replay_controls(tmp_path):
 with TestClient(create_app(ROOT/'data/drilling.xlsx',config=ROOT/'config',database=tmp_path/'db',delay=.1)) as c:
  assert len(c.get('/api/boreholes').json())==4
  s=c.post('/api/replay/start',json={'borehole_id':'SD-P8-001','delay':.1}).json();sid=s['session_id'];assert c.post('/api/replay/pause').status_code==200
  assert c.post('/api/simulation/fault',json={'scenario':'fluid','duration':3}).status_code==200
  assert c.post('/api/replay/resume').status_code==200
  end=time.monotonic()+8
  while time.monotonic()<end:
   rows=c.get('/api/history',params={'session_id':sid}).json()
   if sum(r['parameters']['fluid_return']==10 for r in rows)>=3:break
   time.sleep(.05)
  assert sum(r['parameters']['fluid_return']==10 for r in rows)==3
  assert any(r['machine_status']=='critical' for r in rows)
  assert c.post('/api/replay/reset').status_code==200
  assert c.get('/api/history',params={'session_id':sid}).json()
  p={k:rows[0][k] for k in ('measurement_id','machine_id','borehole_id','depth_from','depth_to','timestamp','parameters')};p['measurement_id']='external';p['parameters']['fluid_return']=90
  r=c.post('/api/measurements',json=p);assert r.status_code==200 and r.json()['mode']=='external';assert c.post('/api/measurements',json=p).json()['seq']==r.json()['seq']
