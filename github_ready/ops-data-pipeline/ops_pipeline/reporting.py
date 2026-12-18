"""Consistent read snapshot -> auditable, portable report directory."""
from __future__ import annotations
import csv
import hashlib
from html import escape
import json
import os
from pathlib import Path
import shutil
import tempfile
from . import __version__
from .contract import ContractError, Order
from .storage import connect


def snapshot(db):
    con=connect(db, require_initialized=True)
    try:
        con.execute('BEGIN')
        daily_sql=Path(__file__).with_name('daily.sql').read_text(encoding='utf-8')
        customers_sql=Path(__file__).with_name('customers.sql').read_text(encoding='utf-8')
        daily=[dict(row) for row in con.execute(daily_sql)]
        customers=[dict(row) for row in con.execute(customers_sql)]
        orders=[dict(row) for row in con.execute('SELECT * FROM orders ORDER BY order_id')]
        runs=[dict(row) for row in con.execute('SELECT * FROM ingestion_runs ORDER BY run_id')]
        quarantined=[dict(row) for row in con.execute('SELECT * FROM quarantine ORDER BY run_id,source_line')]
        registry_hash=con.execute("SELECT value FROM metadata WHERE key='customer_source_sha256'").fetchone()[0]
        con.commit()
        paid=[order for order in orders if order['status']=='paid']
        summary={
            'current_order_count':len(orders), 'paid_order_count':len(paid),
            'paid_value_cents':sum(order['amount_cents'] for order in paid),
            'paid_customer_count':len({order['customer_id'] for order in paid}),
            'fully_refunded_count':sum(order['status']=='refunded' for order in orders),
            'quarantined_rows':len(quarantined), 'committed_batch_count':len(runs)}
        logical=json.dumps(orders,sort_keys=True,separators=(',',':'))
        manifest={
            'schema_version':1, 'project_version':__version__, 'data_kind':'synthetic_learning_fixture',
            'customer_source_sha256':registry_hash,
            'current_orders_sha256':hashlib.sha256(logical.encode()).hexdigest(),
            'query_sha256':{'daily.sql':hashlib.sha256(daily_sql.encode()).hexdigest(),
                            'customers.sql':hashlib.sha256(customers_sql.encode()).hexdigest()},
            'sources':[{'run_id':run['run_id'],'source_name':run['source_name'],
                        'source_sha256':run['source_sha256']} for run in runs],
            'metric_contract':{
                'grain':'latest accepted revision of each order',
                'paid_value_cents':'sum amount_cents for current status paid; integer NZD cents',
                'fully_refunded_value_cents':'original amount of currently fully-refunded orders, not an additional negative sale',
                'date':'original order_date; not payment date or ingestion date',
                'partial_refunds':'not supported in this reference'},
            'summary':summary}
        return {'summary':summary,'daily':daily,'customers':customers,'quarantine':quarantined,
                'runs':runs,'manifest':manifest}
    finally:
        con.close()


def safe_cell(value):
    # Excel/Sheets may treat textual cells as formulae even when CSV quoting is used.
    if isinstance(value,str) and value.startswith(('=','+','-','@','\t','\r')):
        return "'"+value
    return value


def write_csv(path, rows, columns):
    with Path(path).open('w',encoding='utf-8',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=columns)
        writer.writeheader()
        writer.writerows({key:safe_cell(row.get(key,'')) for key in columns} for row in rows)


def html_table(rows, columns):
    labels=''.join('<th>'+escape(column)+'</th>' for column in columns)
    body=''.join('<tr>'+''.join('<td>'+escape(str(row.get(column,'')))+'</td>' for column in columns)+'</tr>' for row in rows)
    return '<table><thead><tr>'+labels+'</tr></thead><tbody>'+body+'</tbody></table>'


def report(db, output):
    data=snapshot(db)
    target=Path(output)
    if target.exists():
        raise ContractError('Report directory already exists; choose a new output directory to preserve old evidence.')
    target.parent.mkdir(parents=True,exist_ok=True)
    temporary=Path(tempfile.mkdtemp(prefix='.ops-report-',dir=target.parent))
    try:
        write_csv(temporary/'daily.csv',data['daily'],['order_date','order_count','paid_order_count',
            'paid_value_cents','fully_refunded_count','fully_refunded_value_cents'])
        write_csv(temporary/'customers.csv',data['customers'],['customer_id','name','region','paid_order_count','paid_value_cents'])
        write_csv(temporary/'quarantine.csv',data['quarantine'],['run_id','source_line','reason','raw_json'])
        (temporary/'manifest.json').write_text(json.dumps(data['manifest'],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        cards=''.join('<article><b>'+escape(str(value))+'</b><span>'+escape(key)+'</span></article>' for key,value in data['summary'].items())
        html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Operations data quality report</title>
<style>body{font:17px/1.55 system-ui,sans-serif;max-width:1100px;margin:40px auto;padding:0 24px;color:#163b3b;background:#f7f7f1}h1{font-size:34px}.cards{display:flex;flex-wrap:wrap;gap:12px}article{padding:16px;background:white;border:1px solid #ccd9cf;border-radius:10px;min-width:170px}article b{font-size:28px;display:block}article span{font-size:13px}table{width:100%;border-collapse:collapse;background:white;margin:16px 0}th,td{text-align:left;padding:10px;border-bottom:1px solid #dce5dd}th{background:#dfeadf}.scroll{overflow-x:auto}.note{padding:18px;background:#e5eee2;border-radius:10px}code{overflow-wrap:anywhere}footer{margin-top:30px;color:#526666}</style>
<h1>Operations data quality report</h1><p class="note">Synthetic learning data. Latest accepted order revision; integer NZD cents. Paid value excludes pending, cancelled and fully-refunded orders. This is a current-state operational report, not a bank reconciliation or a claim of business impact.</p><section class="cards">'''+cards+'</section><h2>Daily current-state summary</h2><div class="scroll">'+html_table(data['daily'],['order_date','order_count','paid_order_count','paid_value_cents','fully_refunded_count'])+'</div><h2>Customers, including zero paid orders</h2><div class="scroll">'+html_table(data['customers'],['customer_id','name','region','paid_order_count','paid_value_cents'])+'</div><h2>Lineage</h2><p>Compare manifest.json, source file SHA-256 values and the query hashes when explaining this result.</p><div class="scroll">'+html_table(data['manifest']['sources'],['run_id','source_name','source_sha256'])+'</div><footer>No uploaded data, credentials or network service required. Reproduce from the committed synthetic CSV files.</footer></html>'
        (temporary/'index.html').write_text(html,encoding='utf-8')
        # Rename exposes the complete report bundle together, rather than half-written files.
        temporary.rename(target)
    except Exception:
        shutil.rmtree(temporary,ignore_errors=True)
        raise
    return {'status':'reported','output_directory':str(target),'summary':data['summary'],
            'manifest':'manifest.json','files':['index.html','daily.csv','customers.csv','quarantine.csv','manifest.json']}


def verify(db):
    con=connect(db,require_initialized=True)
    try:
        integrity=con.execute('PRAGMA integrity_check').fetchone()[0]
        foreign_errors=[list(row) for row in con.execute('PRAGMA foreign_key_check')]
        issues=[]
        if integrity!='ok': issues.append('sqlite_integrity')
        if foreign_errors: issues.append('foreign_key_violation')
        for row in con.execute('SELECT * FROM order_versions'):
            order=Order(*(row[key] for key in ('order_id','revision','customer_id','order_date','status','amount_cents')))
            if order.digest()!=row['payload_sha256']: issues.append('payload_hash_mismatch:'+row['order_id'])
        if con.execute('''SELECT COUNT(*) FROM current_orders c WHERE revision !=
            (SELECT MAX(revision) FROM order_versions v WHERE v.order_id=c.order_id)''').fetchone()[0]:
            issues.append('current_revision_not_latest')
        if con.execute('''SELECT COUNT(DISTINCT v.order_id) FROM order_versions v
            LEFT JOIN current_orders c ON c.order_id=v.order_id WHERE c.order_id IS NULL''').fetchone()[0]:
            issues.append('missing_current_order')
        for run in con.execute('SELECT * FROM ingestion_runs'):
            if run['input_rows']!=run['accepted_rows']+run['rejected_rows']:
                issues.append('row_accounting:'+str(run['run_id']))
            if run['accepted_rows']!=sum(run[key] for key in ('inserted_rows','updated_rows','unchanged_rows','stale_rows')):
                issues.append('accepted_accounting:'+str(run['run_id']))
        return {'ok':not issues,'issues':issues,'scope':'database_integrity_hashes_and_accounting_not_learning_mastery'}
    finally:
        con.close()
