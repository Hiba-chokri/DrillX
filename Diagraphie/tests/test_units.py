import copy
import csv
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from zipfile import ZipFile

from Diagraphie.drillx import units
from Diagraphie.drillx.parser import DataError,parse_csv,parse_tfd
from Diagraphie.drillx.processing import apply
import Diagraphie.server as server


def stepped_data(uranium_only=False):
    rows=['depth_m,GR_API,K_pct,U_ppm,Th_ppm']
    for i in range(100):
        block=i//25
        rows.append(f'{i*.05:.3f},100,{1 if uranium_only else [1,3,1.5,4][block]},{[2,12,5,18][block]},{3 if uranium_only else [3,14,6,19][block]}')
    data=parse_csv(('\n'.join(rows)).encode(),'STEP_UP.csv');apply(data)
    return data


def request(data,operation,**values):
    return dict(operation=operation,expected_revision=units.current(data)['revision'],expected_processing_revision=len(data['history']),**values)


class UnitDetectionTests(unittest.TestCase):
    def test_joint_steps_are_found_and_source_is_immutable(self):
        data=stepped_data();before=copy.deepcopy(data)
        result=units.update(data,request(data,'detect'))
        self.assertEqual(len(result['boundaries']),3)
        for actual,expected in zip(result['boundaries'],[1.225,2.475,3.725]):
            self.assertAlmostEqual(actual['depth_m'],expected,places=8)
            self.assertGreaterEqual(len(actual['support_fields']),2)
        self.assertEqual(len(result['units']),4)
        self.assertEqual(result['status'],'proposed')
        for key in before:self.assertEqual(data[key],before[key],key)
        self.assertEqual(result['units'][0]['means']['K_pct'],1)
        self.assertEqual(result['units'][0]['reading_count'],25)

    def test_flat_logs_single_spikes_and_uranium_only_are_not_contacts(self):
        for mode in ('flat','spike','uranium_only'):
            data=stepped_data(uranium_only=True)
            if mode!='uranium_only':
                for row in data['raw']:
                    row.update(K_pct=1,U_ppm=2,Th_ppm=3)
                if mode=='spike':data['raw'][40].update(K_pct=100,U_ppm=100,Th_ppm=100)
                apply(data)
            result=units.update(data,request(data,'detect'))
            self.assertEqual(result['boundaries'],[],mode)
            self.assertEqual(len(result['units']),1)

    def test_gaps_missing_and_flagged_data_split_support(self):
        data=stepped_data()
        data['raw'][50]['U_ppm']=None
        for row in data['raw'][75:]:row['depth_m']+=2
        data['raw'][20]['chi2']=10
        apply(data)
        result=units.update(data,request(data,'detect',settings={'exclude_flagged':True}))
        self.assertEqual(len(result['coverage']),4)
        self.assertEqual(result['summary']['excluded_readings'],2)
        for boundary in result['boundaries']:
            block=result['coverage'][boundary['block']]
            self.assertTrue(block['top_m']<boundary['depth_m']<block['bottom_m'])
        with self.assertRaises(DataError):units.update(data,request(data,'save',boundaries=[{'depth_m':4.5}]))
        with self.assertRaises(DataError):units.update(data,request(data,'save',boundaries=[{'depth_m':2.5}]))

    def test_edit_review_history_and_changes_require_new_review(self):
        data=stepped_data();result=units.update(data,request(data,'detect'))
        boundaries=copy.deepcopy(result['boundaries']);boundaries[0]['depth_m']=1.3
        saved=units.update(data,request(data,'save',boundaries=boundaries))
        self.assertEqual(saved['status'],'adjusted');self.assertEqual(saved['boundaries'][0]['source'],'manual')
        self.assertIsNone(saved['boundaries'][0]['contrast'])
        self.assertEqual(saved['units'][0]['bottom_m'],1.3)
        before=copy.deepcopy(data)
        with self.assertRaises(DataError):units.update(data,request(data,'review',boundaries=boundaries,reviewer=''))
        self.assertEqual(data,before)
        reviewed=units.update(data,request(data,'review',boundaries=boundaries,reviewer='Geologist test',note='Checked against reference observations'))
        self.assertEqual(reviewed['status'],'reviewed');self.assertEqual(reviewed['review']['reviewer'],'Geologist test')
        self.assertEqual(len(data['geological_units']['history']),3)
        saved=units.update(data,request(data,'save',boundaries=boundaries))
        self.assertEqual(saved['status'],'adjusted');self.assertIsNone(saved['review'])
        self.assertEqual(data['geological_units']['history'][2]['review']['reviewer'],'Geologist test')

    def test_manual_add_remove_duplicate_depths_and_invalid_settings(self):
        data=stepped_data();result=units.update(data,request(data,'detect'))
        saved=units.update(data,request(data,'save',boundaries=[{'id':'manual','depth_m':.9}]))
        self.assertEqual(len(saved['units']),2)
        self.assertEqual(saved['boundaries'][0]['source'],'manual')
        before=copy.deepcopy(data)
        for boundaries in ([{'depth_m':-1}],[{'depth_m':0}],[{'depth_m':5}],
                           [{'depth_m':1},{'depth_m':1}],[{'id':'same','depth_m':1},{'id':'same','depth_m':2}],
                           [{'depth_m':True}],[{'depth_m':float('nan')}],None):
            with self.subTest(boundaries=boundaries),self.assertRaises(DataError):units.update(data,request(data,'save',boundaries=boundaries))
            self.assertEqual(data,before)
        for config in ({'window_m':0},{'window_m':True},{'min_thickness_m':-1},{'contrast_threshold':0},{'exclude_flagged':'yes'}):
            with self.assertRaises(DataError):units.update(data,request(data,'detect',settings=config))
        self.assertEqual(units.update(data,request(data,'save',boundaries=[]))['boundaries'],[])

    def test_stale_measurements_and_other_sessions_cannot_overwrite_reviews(self):
        data=stepped_data();initial=request(data,'detect');units.update(data,initial)
        with self.assertRaises(DataError):units.update(data,initial)
        before=copy.deepcopy(data['geological_units'])
        apply(data,{'depth_shift':.5})
        self.assertTrue(units.view(data)['stale'])
        self.assertEqual(data['geological_units'],before)
        with self.assertRaises(DataError):units.export_csv(data)
        with self.assertRaises(DataError):units.update(data,request(data,'review',boundaries=before['boundaries'],reviewer='Test'))
        fresh=units.update(data,request(data,'detect'))
        self.assertFalse(fresh['stale']);self.assertEqual(fresh['status'],'proposed');self.assertIsNone(fresh['review'])
        for boundary,previous in zip(fresh['boundaries'],before['boundaries']):self.assertAlmostEqual(boundary['depth_m'],previous['depth_m']+.5)

    def test_short_incomplete_reverse_and_duplicate_depths(self):
        data=stepped_data()
        data['processed']=list(reversed(data['processed']))
        data['processed'].append(dict(data['processed'][0],sample=999))
        result=units.update(data,request(data,'detect'))
        self.assertEqual(len(result['boundaries']),3)
        data=parse_csv(b'depth_m,U_ppm\n0,1\n0.05,3\n','missing.csv');apply(data)
        with self.assertRaises(DataError):units.update(data,request(data,'detect'))
        data=parse_csv(b'depth_m,K_pct,U_ppm,Th_ppm\n0,0,0,0\n0.05,0,0,0\n','zero.csv');apply(data)
        result=units.update(data,request(data,'detect'))
        self.assertEqual(result['units'][0]['means']['U_ppm'],0)

    def test_csv_preserves_review_and_source_revisions(self):
        data=stepped_data();result=units.update(data,request(data,'detect'))
        units.update(data,request(data,'review',boundaries=result['boundaries'],reviewer='Test',note='Hypothesis'))
        rows=list(csv.DictReader(io.StringIO(units.export_csv(data).decode('utf-8-sig'))))
        self.assertEqual(len(rows),4);self.assertEqual(rows[0]['status'],'reviewed');self.assertEqual(rows[0]['reviewer'],'Test')
        self.assertEqual(rows[0]['processing_revision'],'1');self.assertEqual(rows[0]['units_revision'],'2')


class UnitsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.old_dir=server.DATA_DIR;server.DATA_DIR=Path(cls.temp.name)
        cls.httpd=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.httpd.serve_forever,daemon=True);cls.thread.start();cls.base=f'http://127.0.0.1:{cls.httpd.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown();cls.httpd.server_close();cls.thread.join();server.DATA_DIR=cls.old_dir;cls.temp.cleanup()
    def call(self,path,body=None):
        content=json.dumps(body).encode() if isinstance(body,dict) else body
        return urlopen(Request(self.base+path,data=content),timeout=20)
    def test_generate_edit_review_persist_export_and_invalidate(self):
        data=stepped_data();stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=['depth_m','GR_API','K_pct','U_ppm','Th_ppm'],extrasaction='ignore');writer.writeheader();writer.writerows(data['raw'])
        data=json.load(self.call('/api/upload?filename=STEP_UP.csv',stream.getvalue().encode()))
        path='/api/datasets/'+data['id'];route=path+'/units'
        before=(server.dataset_path(data['id'])/'dataset.json').read_bytes()
        self.assertEqual(json.load(self.call(route))['status'],'not_generated')
        self.assertEqual((server.dataset_path(data['id'])/'dataset.json').read_bytes(),before)
        result=json.load(self.call(route,request(data,'detect')))
        self.assertEqual(len(result['boundaries']),3)
        body={'operation':'review','expected_revision':result['revision'],'expected_processing_revision':1,'boundaries':result['boundaries'],'reviewer':'Geologist test'}
        reviewed=json.load(self.call(route,body));self.assertEqual(reviewed['status'],'reviewed')
        saved=json.load(self.call(path))
        for key in ['raw','processed','spectra','history']:self.assertEqual(saved[key],data[key])
        self.assertEqual(saved['geological_units']['review']['reviewer'],'Geologist test')
        with self.assertRaises(HTTPError):self.call(route,body)
        self.assertEqual(self.call(path+'/export/units').status,200)
        with ZipFile(io.BytesIO(self.call(path+'/export/zip').read())) as z:
            self.assertIn('geological_units.csv',z.namelist());self.assertIn('geological_units_history.json',z.namelist())
        self.call(path+'/process',{'options':{'depth_shift':.5},'edits':[]})
        self.assertTrue(json.load(self.call(route))['stale'])
        with self.assertRaises(HTTPError):self.call(path+'/export/units')
        with ZipFile(io.BytesIO(self.call(path+'/export/zip').read())) as z:
            self.assertNotIn('geological_units.csv',z.namelist());self.assertTrue(json.loads(z.read('geological_units_history.json'))['stale'])
