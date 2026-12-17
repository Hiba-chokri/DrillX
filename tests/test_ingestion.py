import asyncio
from pathlib import Path
from datetime import datetime, timezone
import pytest
from openpyxl import Workbook
from drillx.bootstrap import load_parameters, build_application
from drillx.infrastructure.ingestion.excel import ExcelDataSource
from drillx.application.streaming import ProcessStream

CONFIG = Path(__file__).resolve().parents[1]/'config'

@pytest.fixture
def workbook(tmp_path):
    registry = load_parameters(CONFIG/'parameters.json')
    wb=Workbook(); ws=wb.active; ws.title='Mesures (simulées)'
    ws.append(['Sondage','De (m)','À (m)','Horodatage',*[d.aliases[-1] for d in registry.definitions()],'Dureté estimée UCS (MPa)'])
    for b in ('A','B'):
        for i in range(2):
            ws.append([b,i*.5,(i+1)*.5,datetime(2026,11,2,7,i),*range(1,13),999])
    path=tmp_path/'test.xlsx'; wb.save(path); return path

def source(path,**kw):
    return ExcelDataSource(path,load_parameters(CONFIG/'parameters.json'),machine_id='M',source_timezone='Africa/Casablanca',delay=0,**kw)

def test_mapping_and_leakage(workbook):
    records=list(source(workbook).read()); assert len(records)==4
    assert len(records[0].parameters)==12 and records[0].parameters['thrust']==3
    assert 999 not in records[0].parameters.values()
    from zoneinfo import ZoneInfo
    assert records[0].timestamp==datetime(2026,11,2,7,tzinfo=ZoneInfo("Africa/Casablanca")).astimezone(timezone.utc)
    assert records[0].measurement_id==list(source(workbook).read())[0].measurement_id

def test_selection(workbook):
    assert len(list(source(workbook,borehole='B').read()))==2
    with pytest.raises(ValueError,match='Unknown borehole'): list(source(workbook,borehole='C').read())

def test_stream_integration(workbook):
    app=build_application(CONFIG)
    async def collect(): return [r async for r in ProcessStream(source(workbook),app).run(3)]
    results=asyncio.run(collect()); assert len(results)==3
    assert len(app.repository.get_recent('M','A',10))==2
    assert len(app.repository.get_recent('M','B',10))==1
    assert all(r.received_at.tzinfo and not r.context.quality_flags for r in results)

def test_invalid_row(workbook):
    from openpyxl import load_workbook
    wb=load_workbook(workbook); wb.active.cell(2,5,'bad'); wb.save(workbook)
    with pytest.raises(ValueError,match='Excel row 2'): list(source(workbook).read())
    errors=[]; assert len(list(source(workbook,on_error=lambda *e:errors.append(e)).read()))==3
    assert errors[0][0]==2

def test_duplicate(workbook):
    from openpyxl import load_workbook
    wb=load_workbook(workbook); ws=wb.active; ws.append([c.value for c in ws[2]]); wb.save(workbook)
    with pytest.raises(ValueError,match='Duplicate'): list(source(workbook).read())
