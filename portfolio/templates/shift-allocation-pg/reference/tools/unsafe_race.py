"""Deliberately WRONG read-then-write: isolated synthetic schema only, never API code."""
import _bootstrap
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from threading import Barrier
import uuid
from shift_api.db import connect, drop_owned_schema, EnvironmentBlocked
from shift_api.seed import initialize

def main():
    output=Path('evidence/unsafe-race.json')
    output.parent.mkdir(exist_ok=True)
    report={'status':'running','warning':'deliberately unsafe isolated counterexample; not production/service code'}
    output.write_text(json.dumps(report),encoding='utf-8')
    original=os.environ.get('B8_PG_SCHEMA')
    os.environ['B8_PG_SCHEMA']='careergym_shift_test_'+uuid.uuid4().hex
    created=False
    try:
        initialize();created=True
        rendezvous=Barrier(2,timeout=4)
        def unsafe(employee):
            with connect() as c:
                available=c.execute('''SELECT capacity-(SELECT count(*) FROM assignments WHERE shift_id='shift-a1' AND state='active') AS remaining
                    FROM shifts WHERE shift_id='shift-a1' ''').fetchone()['remaining']
                rendezvous.wait()  # Both distinct transactions have observed the same last slot.
                if available>0:
                    c.execute("INSERT INTO assignments VALUES (%s,'shift-a1',%s,'site-a1','active',1)",('unsafe_'+employee,employee))
                return {'employee':employee,'observed_remaining':available}
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(unsafe,e) for e in ('employee-a1','employee-a2')]
            observations=[future.result(timeout=12) for future in futures]
        with connect() as c:
            actual=c.execute("SELECT count(*) AS n FROM assignments WHERE state='active'").fetchone()['n']
        report.update(observations=observations,active=actual,capacity=1,
                      status='expected_failure_reproduced' if actual==2 and all(x['observed_remaining']==1 for x in observations) else 'failed')
    except Exception as error:
        report.update(status='environment_blocked' if isinstance(error,EnvironmentBlocked) else 'failed',error_type=type(error).__name__)
    finally:
        try:
            if created:drop_owned_schema()
            report['cleanup']='dropped_owned_schema' if created else 'not_created'
        except Exception:report.update(status='failed',cleanup='failed')
        if original is None:os.environ.pop('B8_PG_SCHEMA',None)
        else:os.environ['B8_PG_SCHEMA']=original
        output.write_text(json.dumps(report,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'report':str(output)}))
    return 0 if report['status']=='expected_failure_reproduced' else 2
if __name__=='__main__':raise SystemExit(main())
