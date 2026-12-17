from datetime import datetime, timezone
from pathlib import Path
from dataclasses import replace
import ast
import pytest
from drillx.domain.measurement import DrillingMeasurement
from drillx.domain.parameter import ParameterDefinition
from drillx.domain.results import AnomalyResult, Status
from drillx.domain.maintenance import MaintenanceRecommendation
from drillx.application.context import ProcessingContext
from drillx.application.engines import AnomalyProcessor, MaintenanceEngine
from drillx.application.pipeline import ProcessingPipeline
from drillx.application.events import Event
from drillx.infrastructure.event_bus import EventBus
from drillx.infrastructure.repository import InMemoryRepository
from drillx.infrastructure.registry import FactoryRegistry
from drillx.bootstrap import build_application
ROOT = Path(__file__).resolve().parents[1]
def measurement(values=None):
    return DrillingMeasurement("1","m","b",0,.5,datetime.now(timezone.utc),values or {"rotation":500})
def test_parameter_extension():
    app = build_application(ROOT / "config")
    app.parameters.register(ParameterDefinition("temperature","Temperature","°C",required=False))
    values = {d.id: 1 for d in app.parameters.definitions()}
    context, errors = app.execute(measurement(values))
    assert not errors and not context.quality_flags and context.measurement.parameters["temperature"] == 1
    values["temperature"] = 99
    assert context.measurement.parameters["temperature"] == 1
    with pytest.raises(TypeError): context.measurement.parameters["temperature"] = 2
@pytest.mark.parametrize("score", [.1,.9])
def test_strategy(score):
    class Fake:
        def detect(self, context): return AnomalyResult(Status.AVAILABLE, score=score)
    result = ProcessingPipeline([AnomalyProcessor(Fake())]).process(ProcessingContext(measurement()))
    assert result.results["anomaly"].score == score

def test_maintenance_extension():
    class Strategy:
        def analyze(self, context): return [MaintenanceRecommendation("fake","inspect")]
    assert len(MaintenanceEngine([Strategy(),Strategy()]).analyze(ProcessingContext(measurement()))) == 2

def test_observer_failure_isolation():
    bus = EventBus(); seen = []
    def broken(event): raise RuntimeError("test")
    bus.subscribe("test",broken); bus.subscribe("test",seen.append)
    event = Event("test","1","m","b")
    assert len(bus.publish(event)) == 1 and seen == [event]

def test_repository_scope():
    repo = InMemoryRepository(); m = measurement(); repo.save(m); repo.save(m)
    repo.save(replace(m,borehole_id="other"))
    assert repo.get_recent("m","b",10) == (m,)
    assert repo.get_recent("m","b",0) == ()

def test_repository_injection():
    class Alternative(InMemoryRepository): pass
    repo = Alternative(); app = build_application(ROOT / "config",repository=repo)
    m = measurement({d.id:1 for d in app.parameters.definitions()})
    app.execute(m); assert repo.get_recent("m","b",1) == (m,)

def test_invalid_pipeline_order():
    class NeedsFeatures:
        requires = frozenset({"features"}); provides = frozenset({"output"})
    with pytest.raises(ValueError): ProcessingPipeline([NeedsFeatures()])

def test_registry():
    registry = FactoryRegistry(); registry.register("test",dict)
    assert registry.create("test",x=1) == {"x":1}
    with pytest.raises(ValueError): registry.register("test",dict)

def test_rejected_measurement():
    app = build_application(ROOT / "config")
    context, errors = app.execute(measurement())
    assert context.quality_flags and not errors
    assert not app.repository.get_recent("m","b",10)

def test_architecture():
    for layer, forbidden in [("domain",("application","infrastructure","presentation","bootstrap")),("application",("infrastructure","presentation","bootstrap"))]:
        for path in (ROOT / "src/drillx" / layer).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                names = [a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or ""] if isinstance(node,ast.ImportFrom) else []
                assert not any(n.startswith("drillx."+f) for n in names for f in forbidden), path

def test_timezone_and_invalid_numeric():
    with pytest.raises(ValueError): replace(measurement(),timestamp=datetime.now())
    with pytest.raises(ValueError): measurement({"rotation":float("nan")})
