from datetime import datetime,timezone
from drillx.domain.measurement import DrillingMeasurement
from drillx.application.context import ProcessingContext
from drillx.application.analytics.monitoring import LimitRule,SensorMaintenance,AnalyticalRule
from drillx.domain.results import AnomalyResult,Status,ChangeResult
from drillx.domain.alert import Severity
from drillx.infrastructure.history import HistoryStore
from drillx.application.engines import MaintenanceEngine,AlertEngine

def context(): return ProcessingContext(DrillingMeasurement('x','m','b',0,.5,datetime.now(timezone.utc),{'vibration':5}))
def test_independent_limit():
    c=context();c.results['anomaly']=AnomalyResult(Status.AVAILABLE,anomalous=False);assert LimitRule({'vibration':{'max':4}}).evaluate(c)[0].severity==Severity.CRITICAL

def test_maintenance_extension():
    c=context();c.results['anomaly']=AnomalyResult(Status.AVAILABLE,anomalous=True,abnormal_parameters=('vibration',));assert MaintenanceEngine([SensorMaintenance('vibration','inspect')]).analyze(c)[0].message=='inspect'

def test_change_and_anomaly_independent():
    c=context();c.results.update(anomaly=AnomalyResult(Status.AVAILABLE,anomalous=True),change=ChangeResult(Status.AVAILABLE,changed=True));assert len(AlertEngine([AnalyticalRule()]).evaluate(c))==2

def test_history(tmp_path):
    p=tmp_path/'history.db';s=HistoryStore(p);s.append({'x':1});s.append({'x':2});s.close();s=HistoryStore(p);assert s.recent(after=1)==[{'seq':2,'x':2}];s.close()

def test_api_error_and_dashboard(tmp_path):
    from fastapi.testclient import TestClient
    from drillx.presentation.api import create_app
    with TestClient(create_app(tmp_path/'missing.xlsx',database=tmp_path/'db.sqlite',delay=0)) as c:
        assert c.get('/').status_code==200
        assert c.get('/api/parameters').status_code==200
        assert c.get('/api/history').json()==[]
        assert c.get('/api/history?limit=0').status_code==422
        with c.websocket_connect('/ws') as ws: assert ws.receive_json()['type']=='status'
