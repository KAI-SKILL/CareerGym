"""Finite, fail-closed verification; a missing PG service is never a pass."""
import _bootstrap
import json
from pathlib import Path
import subprocess
import sys
import time
COMMANDS=[['tools/check_environment.py'],['-m','unittest','discover','-s','tests','-v'],
          ['tools/unsafe_race.py'],['tools/smoke.py','--output','evidence/http-smoke.json']]
def main():
    output=Path('evidence/verification.json');output.parent.mkdir(exist_ok=True)
    report={'status':'running','commands':[],'runtime_seconds':0}
    output.write_text(json.dumps(report),encoding='utf-8')
    began=time.monotonic()
    for argv in COMMANDS:
        try:
            result=subprocess.run([sys.executable]+argv,timeout=150,capture_output=True,text=True,encoding='utf-8',errors='replace')
            entry={'argv':argv,'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr}
        except subprocess.TimeoutExpired:
            entry={'argv':argv,'returncode':124,'error':'finite command timeout'}
        report['commands'].append(entry)
        if entry['returncode']!=0:
            report['status']='environment_blocked' if argv==COMMANDS[0] else 'failed'
            break
    else:report['status']='passed'
    report['runtime_seconds']=round(time.monotonic()-began,3)
    output.write_text(json.dumps(report,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'commands':len(report['commands']),'report':str(output)}))
    return 0 if report['status']=='passed' else 2
if __name__=='__main__':raise SystemExit(main())
