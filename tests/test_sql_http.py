"""SQL route integration using real HTTP and persistent SQLite workspaces."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import create_server

REPORT = """SELECT c.customer_id, c.name,
COUNT(DISTINCT o.order_id) AS paid_orders,
COALESCE(SUM(i.qty*i.unit_price_cents),0) AS revenue_cents
FROM customers c LEFT JOIN orders o
ON o.customer_id=c.customer_id AND o.status='paid'
LEFT JOIN order_items i ON i.order_id=o.order_id
GROUP BY c.customer_id,c.name ORDER BY c.customer_id;"""

class SqlHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.start()
        status,self.boot=self.request('GET','/api/sql/bootstrap')
        self.assertEqual(status,200)
        self.token=self.boot['token']

    def start(self):
        self.server=create_server(Path(self.tmp.name),port=0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.port=self.server.server_address[1]

    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join(5)

    def tearDown(self):
        self.stop();self.tmp.cleanup()

    def request(self,method,path,payload=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=20)
        h={'Content-Type':'application/json'}
        if hasattr(self,'token'):h['X-CareerGym-Token']=self.token
        h.update(headers or {})
        c.request(method,path,None if payload is None else json.dumps(payload),h)
        r=c.getresponse();raw=r.read();status=r.status;ctype=r.getheader('Content-Type','');c.close()
        return status,json.loads(raw) if 'application/json' in ctype else raw

    def save(self,task_id,**changes):
        state=self.request('GET','/api/sql/bootstrap')[1]['state']
        status,out=self.request('POST','/api/sql/save',{'expected_revision':state['revision'],'task':{'id':task_id,**changes}})
        self.assertEqual(status,200,out)
        return out['state']

    def test_routes_keep_python_and_sql_separate_and_serve_assets(self):
        for path in ['/','/sql','/sql.js','/sql.css']:
            self.assertEqual(self.request('GET',path)[0],200,path)
        py=self.request('GET','/api/bootstrap')[1]
        self.assertIn('practice',py['state']['tasks'])
        self.assertIn('report',self.boot['state']['tasks'])
        self.assertEqual(self.boot['state']['tasks']['build-B']['sql'],'')
        self.assertNotIn('REFERENCES',self.boot['lesson'])

    def test_actual_run_submit_change_restart_and_historical_evidence(self):
        self.save('report',sql=REPORT,prediction='1:2单4700；2:1单3500；3和4为零',explanation='按客户编号保留全部客户')
        status,out=self.request('POST','/api/sql/run',{'task_id':'report','mode':'run'})
        self.assertEqual(status,200,out)
        self.assertEqual(out['attempt']['actual']['rows'],[[1,'阿林店',2,4700],[2,'阿莫店',1,3500],[3,'陈记',0,0],[4,'吴记',0,0]])
        self.assertNotEqual(out['state']['tasks']['report']['status'],'passed')
        status,out=self.request('POST','/api/sql/run',{'task_id':'report','mode':'submit'})
        self.assertEqual(status,200,out)
        self.assertEqual(out['attempt']['status'],'passed',out)
        attempt_id=out['attempt']['id']
        new_sql=REPORT+'\n-- my saved revision'
        state=self.save('report',sql=new_sql)
        self.assertEqual(state['tasks']['report']['status'],'needs_recheck')
        self.stop();self.start()
        boot=self.request('GET','/api/sql/bootstrap')[1];self.token=boot['token']
        self.assertEqual(boot['state']['tasks']['report']['sql'],new_sql)
        status,old=self.request('GET','/api/sql/attempt?id='+attempt_id)
        self.assertEqual(status,200)
        self.assertEqual(old['attempt']['snapshot']['sql'],REPORT)
        self.assertEqual(old['attempt']['status'],'passed')

    def test_sql_routes_require_token_and_origin(self):
        for headers in [{'X-CareerGym-Token':'bad'},{'Origin':'https://unrelated.invalid'}]:
            self.assertEqual(self.request('POST','/api/sql/new-task',{},headers)[0],403)
        self.assertEqual(self.request('GET','/api/sql/attempt?id=../../state')[0],404)

    def test_conflict_does_not_erase_first_sql_draft(self):
        rev=self.boot['state']['revision']
        first={'expected_revision':rev,'task':{'id':'report','sql':REPORT}}
        self.assertEqual(self.request('POST','/api/sql/save',first)[0],200)
        status,conflict=self.request('POST','/api/sql/save',{'expected_revision':rev,'task':{'id':'report','sql':'SELECT 0'}})
        self.assertEqual(status,409)
        self.assertEqual(conflict['error']['details']['state']['tasks']['report']['sql'],REPORT)

    def test_help_fresh_construction_and_backup_preserve_records(self):
        status,helped=self.request('POST','/api/sql/help',{'task_id':'build-B','level':3})
        self.assertEqual(status,200,helped)
        self.assertTrue(helped['state']['tasks']['build-B']['answer_viewed'])
        self.assertEqual(helped['state']['tasks']['build-B']['sql'],'')
        status,fresh=self.request('POST','/api/sql/new-task',{})
        self.assertEqual(status,200,fresh)
        task=fresh['state']['tasks'][fresh['task_id']]
        self.assertEqual(task['sql'],'')
        self.assertFalse(task['answer_viewed'])
        self.assertTrue(fresh['state']['tasks']['build-B']['answer_viewed'])
        self.assertEqual(self.request('GET','/api/sql/export')[0],200)

if __name__=='__main__':unittest.main()
