"""Independent finite CLI smoke run; evidence comes from actual subprocesses."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def main():
    results=[]
    with tempfile.TemporaryDirectory(prefix='ops delivery 中文 ') as folder:
        db=Path(folder)/'ops.db'
        def run(*args,expected_exit=0):
            command=[sys.executable,'-m','ops_pipeline',*map(str,args)]
            p=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=15)
            if p.returncode!=expected_exit:raise AssertionError((args,p.returncode,p.stdout,p.stderr))
            value=json.loads(p.stdout if expected_exit==0 else p.stderr)
            results.append({'operation':args[0],'exit_code':p.returncode,'output':value})
            return value
        run('init','--db',db,'--customers','data/customers.csv')
        first=run('ingest','--db',db,'--input','data/orders_initial.csv')
        assert (first['accepted_rows'],first['rejected_rows'])==(7,4)
        assert run('summary','--db',db)['paid_value_cents']==23500
        assert run('ingest','--db',db,'--input','data/orders_initial.csv')['status']=='already_ingested'
        run('ingest','--db',db,'--input','data/orders_conflict.csv',expected_exit=2)
        assert run('summary','--db',db)['paid_value_cents']==23500
        run('ingest','--db',db,'--input','data/orders_corrections.csv')
        summary=run('summary','--db',db)
        assert (summary['current_order_count'],summary['paid_order_count'],summary['paid_value_cents'])==(8,5,21400)
        assert run('verify','--db',db)['ok']
        out=Path(folder)/'delivery report'
        run('report','--db',db,'--out',out)
        manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
        assert manifest['summary']==summary and len(manifest['sources'])==2
        # Keep a portable sample of the actual verified output, not temp directory identities.
        target=ROOT/'artifacts'/'verification';target.mkdir(parents=True,exist_ok=True)
        (target/'latest.json').write_text(json.dumps({'status':'passed','checks':len(results),
            'summary':summary,'manifest':manifest,'scope':'developer_cli_fixture_not_learner_mastery'},indent=2)+'\n',encoding='utf-8')
        (target/'index.html').write_bytes((out/'index.html').read_bytes())
    print(json.dumps({'status':'passed','cli_calls':len(results),'evidence':'artifacts/verification/latest.json'}))

if __name__=='__main__':main()
