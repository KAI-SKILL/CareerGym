import csv
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from ops_pipeline.contract import ContractError, inspect_file, validate_row
from ops_pipeline.storage import initialize, ingest, VersionConflict
from ops_pipeline.reporting import report, snapshot, verify
ROOT=Path(__file__).resolve().parents[1]
HEADER=['order_id','revision','customer_id','order_date','status','amount_cents']

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='ops test 中文 ')
        self.path=Path(self.tmp.name);self.db=self.path/'ops.db'
        initialize(self.db,ROOT/'data/customers.csv')
    def tearDown(self): self.tmp.cleanup()
    def make(self,name,rows):
        path=self.path/name
        with path.open('w',encoding='utf-8',newline='') as file:
            writer=csv.writer(file);writer.writerow(HEADER);writer.writerows(rows)
        return path
    def initial(self): return ingest(self.db,ROOT/'data/orders_initial.csv')
    def query(self,sql):
        with sqlite3.connect(self.db) as con:return con.execute(sql).fetchall()

    def test_inspection_separates_field_and_registry_validation(self):
        r=inspect_file(ROOT/'data/orders_initial.csv')
        self.assertEqual((r['input_rows'],r['shape_valid_rows'],r['rejected_rows']),(11,8,3))
        self.assertEqual(set(r['rejection_reasons']),{'invalid_amount_cents','invalid_order_date','invalid_status'})
        self.assertEqual(self.query('SELECT COUNT(*) FROM orders')[0][0],0)

    def test_strict_integer_cents_and_revision(self):
        row=dict(zip(HEADER,['A','1','C001','2026-01-02','paid','100']))
        for bad in ['1.0','true','-1','01','9'*5000]:
            self.assertEqual(validate_row(row|{'amount_cents':bad})[1],'invalid_amount_cents')
        for bad in ['0','1.0','-1','2147483648']:
            self.assertEqual(validate_row(row|{'revision':bad})[1],'invalid_revision')
        self.assertEqual(validate_row(row|{'amount_cents':'0'})[0].amount_cents,0)

    def test_initial_import_and_quarantine_accounting(self):
        r=self.initial();self.assertEqual((r['accepted_rows'],r['rejected_rows'],r['inserted_rows']),(7,4,7))
        self.assertEqual(snapshot(self.db)['summary'],{'current_order_count':7,'paid_order_count':4,'paid_value_cents':23500,
            'paid_customer_count':3,'fully_refunded_count':1,'quarantined_rows':4,'committed_batch_count':1})
        self.assertEqual({x[0] for x in self.query('SELECT reason FROM quarantine')},
            {'invalid_amount_cents','invalid_order_date','unknown_customer','invalid_status'})

    def test_repeat_bytes_preserves_all_state(self):
        first=self.initial();before=snapshot(self.db);repeat=self.initial()
        self.assertEqual((repeat['status'],repeat['run_id']),('already_ingested',first['run_id']))
        self.assertEqual(snapshot(self.db),before)

    def test_renamed_file_is_same_batch_under_declared_single_source_contract(self):
        first=self.initial();copy=self.path/'renamed.csv';copy.write_bytes((ROOT/'data/orders_initial.csv').read_bytes())
        r=ingest(self.db,copy);self.assertEqual((r['status'],r['run_id']),('already_ingested',first['run_id']))

    def test_correction_preserves_old_versions(self):
        self.initial();r=ingest(self.db,ROOT/'data/orders_corrections.csv')
        self.assertEqual((r['updated_rows'],r['inserted_rows']),(3,1))
        s=snapshot(self.db)['summary'];self.assertEqual((s['paid_value_cents'],s['paid_order_count']),(21400,5))
        self.assertEqual(self.query('SELECT COUNT(*) FROM order_versions')[0][0],11)
        self.assertEqual(self.query("SELECT amount_cents FROM order_versions WHERE order_id='ORD-001' ORDER BY revision"),[(12500,),(13500,)])

    def test_old_version_does_not_replace_new(self):
        self.initial();ingest(self.db,ROOT/'data/orders_corrections.csv')
        r=ingest(self.db,self.make('older.csv',[['ORD-001','1','C001','2026-01-02','paid','12500']]))
        self.assertEqual(r['stale_rows'],1)
        self.assertEqual(self.query("SELECT revision,amount_cents FROM orders WHERE order_id='ORD-001'"),[(2,13500)])

    def test_conflict_rolls_back_preceding_valid_row_and_run(self):
        self.initial();before=snapshot(self.db)
        with self.assertRaises(VersionConflict):ingest(self.db,ROOT/'data/orders_conflict.csv')
        self.assertEqual(snapshot(self.db),before)
        self.assertEqual(self.query("SELECT COUNT(*) FROM order_versions WHERE order_id='ORD-009'")[0][0],0)

    def test_conflict_within_first_batch_rolls_back(self):
        p=self.make('within.csv',[['NEW','1','C001','2026-01-02','paid','100'],['NEW','1','C001','2026-01-02','paid','101']])
        with self.assertRaises(VersionConflict):ingest(self.db,p)
        self.assertEqual(self.query('SELECT COUNT(*) FROM ingestion_runs')[0][0],0)
        self.assertEqual(self.query('SELECT COUNT(*) FROM orders')[0][0],0)

    def test_identical_rows_do_not_duplicate_order(self):
        row=['NEW','1','C001','2026-01-02','paid','100'];r=ingest(self.db,self.make('dupes.csv',[row,row]))
        self.assertEqual((r['inserted_rows'],r['unchanged_rows'],r['accepted_rows']),(1,1,2))
        self.assertEqual(snapshot(self.db)['summary']['paid_value_cents'],100)

    def test_bad_header_and_malformed_csv_preserve_db(self):
        before=snapshot(self.db)
        for name,text in [('header.csv','order_id,amount_cents\nA,10\n'),('broken.csv',','.join(HEADER)+'\n"not-closed')]:
            p=self.path/name;p.write_text(text)
            with self.assertRaises(ContractError):ingest(self.db,p)
        self.assertEqual(snapshot(self.db),before)

    def test_column_mismatch_is_quarantined(self):
        r=ingest(self.db,self.make('columns.csv',[['A','1','C001','2026-01-02','paid'],['B','1','C001','2026-01-02','paid','10','extra']]))
        self.assertEqual((r['accepted_rows'],r['rejected_rows']),(0,2))
        self.assertEqual(self.query('SELECT DISTINCT reason FROM quarantine'),[('column_count',)])

    def test_header_only_batch_valid(self):
        r=ingest(self.db,self.make('empty.csv',[]))
        self.assertEqual((r['input_rows'],r['accepted_rows'],r['rejected_rows']),(0,0,0))
        self.assertEqual(snapshot(self.db)['summary']['paid_value_cents'],0)

    def test_left_join_keeps_zero_paid_customers(self):
        self.initial();r={x['customer_id']:x for x in snapshot(self.db)['customers']}
        self.assertEqual(len(r),5);self.assertEqual(r['C005']['paid_order_count'],0)
        self.assertEqual(r['C004']['paid_value_cents'],0);self.assertEqual(r['C002']['paid_value_cents'],11000)
        self.assertEqual(r['C003']['paid_order_count'],1)
        self.assertEqual(sum(x['paid_value_cents'] for x in r.values()),23500)

    def test_report_bundle_and_no_overwrite(self):
        self.initial();out=self.path/'报告 with spaces';r=report(self.db,out)
        self.assertEqual(set(r['files']),{p.name for p in out.iterdir()})
        m=json.loads((out/'manifest.json').read_text());self.assertEqual(m['summary']['paid_value_cents'],23500)
        self.assertEqual(len(m['sources']),1);self.assertEqual(len(m['sources'][0]['source_sha256']),64)
        with self.assertRaises(ContractError):report(self.db,out)

    def test_html_escaping_and_csv_formula_text(self):
        with sqlite3.connect(self.db) as con:
            con.execute('UPDATE customers SET name=? WHERE customer_id=?',('<script>alert(1)</script>','C001'))
            con.execute('UPDATE customers SET name=? WHERE customer_id=?',('=1+1','C002'))
        self.initial();out=self.path/'safe';report(self.db,out)
        html=(out/'index.html').read_text();self.assertNotIn('<script>',html);self.assertIn('&lt;script&gt;',html)
        with (out/'customers.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        self.assertEqual(rows[1]['name'],"'=1+1")

    def test_verifier_finds_modified_payload(self):
        self.initial();self.assertTrue(verify(self.db)['ok'])
        with sqlite3.connect(self.db) as con:con.execute("UPDATE order_versions SET amount_cents=999 WHERE order_id='ORD-001'")
        r=verify(self.db);self.assertFalse(r['ok']);self.assertIn('payload_hash_mismatch:ORD-001',r['issues'])

    def test_registry_cannot_be_replaced_silently(self):
        self.assertEqual(initialize(self.db,ROOT/'data/customers.csv')['status'],'already_initialized')
        p=self.path/'customers.csv';p.write_text('customer_id,name,region\nC001,Changed,Auckland\n')
        with self.assertRaises(ContractError):initialize(self.db,p)
        self.assertEqual(self.query('SELECT COUNT(*) FROM customers')[0][0],5)

    def test_cli_conflict_and_ascii_safe_unicode_report(self):
        self.initial();p=subprocess.run([sys.executable,'-m','ops_pipeline','ingest','--db',str(self.db),'--input',str(ROOT/'data/orders_conflict.csv')],cwd=ROOT,capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,2);self.assertEqual(json.loads(p.stderr)['error_type'],'VersionConflict')
        self.assertEqual(snapshot(self.db)['summary']['paid_value_cents'],23500)
        # A redirected Windows process can have a non-UTF-8 stdout encoding.
        out=self.path/'报告 with spaces'
        p=subprocess.run([sys.executable,'-m','ops_pipeline','report','--db',str(self.db),'--out',str(out)],
            cwd=ROOT,capture_output=True,text=True,encoding='ascii',timeout=10,
            env=dict(os.environ, PYTHONIOENCODING='ascii'))
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)['output_directory'],str(out))
        self.assertTrue((out/'index.html').is_file())

    def test_missing_db_is_not_created_on_ingest(self):
        p=self.path/'missing.db'
        with self.assertRaises(ContractError):ingest(p,ROOT/'data/orders_initial.csv')
        self.assertFalse(p.exists())

if __name__=='__main__':unittest.main()
