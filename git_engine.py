"""Real local Git learning, with isolated repositories and immutable command evidence."""
from __future__ import annotations
import copy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time

from engine import AppError, atomic_write, now
import git_lesson

VERSION='3.8.0-portfolio'
MAX_TEXT=50000
PROGRAM='''import csv, json, pathlib, sys
path = pathlib.Path(sys.argv[1] if len(sys.argv)>1 else {data!r})
with path.open(encoding="utf-8", newline="") as stream:
    rows = list(csv.DictReader(stream))
selected = [r for r in rows if r[{status!r}] == {active!r}]
result = {{{count!r}: len(selected), {total!r}: sum(int(r[{quantity!r}]) for r in selected)}}
output = pathlib.Path("output")
output.mkdir(exist_ok=True)
(output/"report.json").write_text(json.dumps(result), encoding="utf-8")
print(json.dumps(result))
'''


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def definition(variant):
    stock=variant=='inventory'
    data='inventory/items.csv' if stock else 'data/orders.csv'
    program='stock_report.py' if stock else 'run_report.py'
    seed=('sku,label,on_hand,status\nSKU-A,笔记本,2,active\nSKU-B,便签,4,active\nSKU-C,旧库存,8,inactive\n' if stock else
          'order_id,item,quantity,status\nA01,笔记本,2,confirmed\nA02,文件夹,4,cancelled\nA03,签字笔,3,confirmed\nA04,订书机,1,pending\nA05,便签,5,confirmed\n')
    target=seed.replace('SKU-B,便签,4,active','SKU-B,便签,9,active') if stock else seed.replace('A05,便签,5,confirmed','A05,便签,7,confirmed')
    code=PROGRAM.format(data=data,status='status',active='active' if stock else 'confirmed',
                        count='active_items' if stock else 'order_count',total='total_units' if stock else 'unit_count',quantity='on_hand' if stock else 'quantity')
    readme=f'# {"库存快照" if stock else "订单小报表"}\n\n使用Python 3.11或更新版本，无第三方依赖。\n\n运行：python {program} {data}\n\n这是课程提供的报告程序。当前提交使用原始数据；运行产物写入output/report.json。\n'
    return {'variant':variant,'data_file':data,'program_file':program,'seed_data':seed,'target_data':target,'program':code,'readme':readme,
            'baseline_result':{'active_items':2,'total_units':6} if stock else {'order_count':3,'unit_count':10},
            'expected_result':{'active_items':2,'total_units':11} if stock else {'order_count':3,'unit_count':12},
            'change_request':f'在{data}中只把'+('SKU-B的on_hand从4改为9' if stock else 'A05的quantity从5改为7')+'，其他数据不变；在README说明这次数据修订及正确的运行命令。程序由课程提供，不需要修改。'}


class GitEngine:
    def __init__(self, root, timeout=8):
        self.root=Path(root).resolve()/'git'
        self.root.mkdir(parents=True,exist_ok=True)
        if self.root.is_symlink():raise RuntimeError('Git workspace may not be a symlink')
        self.root_identity=[self.root.stat().st_dev,self.root.stat().st_ino]
        self._validate_roots()
        self.labs=self.root/'labs';self.labs.mkdir(exist_ok=True)
        self.hooks=self.root/'empty-hooks';self.hooks.mkdir(exist_ok=True)
        self.empty_config=self.root/'empty-git-config'
        if not self.empty_config.exists():atomic_write(self.empty_config,'')
        self.state_path=self.root/'state.json'
        self.lock=threading.RLock();self.closed=threading.Event();self.timeout=timeout
        self.processes=set();self.process_lock=threading.Lock()
        self.git=shutil.which(os.environ.get('CAREERGYM_GIT','git'))
        if self.state_path.exists():
            try:
                self.state=json.loads(self.state_path.read_text(encoding='utf-8'))
                if self.state.get('schema_version')!=1 or type(self.state['revision']) is not int or not isinstance(self.state['projects'],dict) or not isinstance(self.state['history'],list):raise ValueError('invalid schema')
                recovered=False
                for p in self.state['projects'].values():
                    if p.get('inflight'):
                        recovered=True
                        event=p.pop('inflight');event.update(status='incomplete',message='上次命令执行中断，实际结果未确认。先检查当前仓库，不自动重放。',finished_at=now(),commands=event.get('commands',[]))
                        self.state['history'].append(event);p['last_result']=event
                        p['status']='needs_recheck'
                if recovered:self.state['revision']+=1
                self._persist(self.state)
            except (OSError,ValueError,KeyError,TypeError) as exc:raise RuntimeError('Git记录无法读取；原文件未覆盖。') from exc
        else:
            self.state={'schema_version':1,'revision':0,'stage':'welcome','active_project':None,'projects':{},'history':[],'created_at':now(),'saved_at':now()}
            self._persist(self.state)

    def _validate_roots(self):
        if self.root.is_symlink() or self.root.resolve()!=self.root or [self.root.stat().st_dev,self.root.stat().st_ino]!=self.root_identity:
            raise AppError('repository_identity','Git工作区根目录被替换，未读写。',409)
        for name in ('labs','checkouts','demonstrations','empty-hooks'):
            path=self.root/name
            if path.is_symlink() or (path.exists() and not path.is_dir()):
                raise AppError('unsafe_path','Git专用目录被替换为链接或文件，未跟随读写。',409)
        for name in ('state.json','empty-git-config'):
            if (self.root/name).is_symlink():raise AppError('unsafe_path','Git状态或配置变成链接，未跟随读写。',409)

    def _persist(self,state):
        self._validate_roots()
        state['saved_at']=now();atomic_write(self.state_path,json.dumps(state,ensure_ascii=False,indent=2));self.state=state

    def close(self):
        self.closed.set()
        with self.process_lock:
            for process in list(self.processes):self._kill(process)

    @staticmethod
    def _kill(p):
        try:
            if os.name=='posix':os.killpg(p.pid,signal.SIGKILL)
            else:p.kill()
        except ProcessLookupError:pass

    def _check(self,payload):
        if self.closed.is_set():raise AppError('server_closing','Git工作区正在关闭。',503)
        if type(payload.get('expected_revision')) is not int or payload['expected_revision']!=self.state['revision']:
            raise AppError('version_conflict','另一页或命令已经更新记录。请保留当前稿并比较。',409,{'state':self.get_state()})

    def _project(self,pid,state=None):
        if not isinstance(pid,str) or pid not in (state or self.state)['projects']:raise AppError('project_not_found','没有找到这个Git项目。',404)
        return (state or self.state)['projects'][pid]

    def _safe_repo(self,p):
        try:return self._safe_repo_unchecked(p)
        except (OSError,UnicodeError) as exc:
            raise AppError('repository_unreadable','仓库身份、目录或配置无法读取；原文件保留，未继续执行。',409) from exc

    def _safe_repo_unchecked(self,p):
        self._validate_roots()
        if p.get('variant') not in {'orders','inventory'} or not re.fullmatch(r'git-[0-9a-f]{12}',str(p.get('id',''))):raise AppError('repository_identity','Git项目记录不完整，未操作。',409)
        expected=definition(p['variant'])
        if set(p.get('known_files',[]))!={'README.md','.gitignore','.env',expected['data_file'],expected['program_file']} or set(p.get('editable_files',[]))!={'README.md','.gitignore',expected['data_file']}:raise AppError('repository_identity','Git文件范围记录改变，未操作。',409)
        path=Path(p['path'])
        if p.get('owner_root')!=str(self.root) or path.parent!=self.labs or path.name!=p['id']:
            raise AppError('repository_identity','这份Git项目属于其他目录；只保留历史，不接管原仓库。',409)
        if path.is_symlink() or not path.is_dir():raise AppError('repository_identity','实验目录丢失或被替换，未执行Git命令。',409)
        identity=[path.stat().st_dev,path.stat().st_ino]
        if identity!=p['directory_identity']:raise AppError('repository_identity','实验目录身份改变，未接管新目录。',409)
        for part in path.rglob('*'):
            if part.is_symlink():raise AppError('unsafe_path','实验中出现符号链接；保留现场并停止，不跟随它读取或写入。',409)
        marker=path/'.careergym-id'
        if not marker.is_file() or marker.read_text(encoding='utf-8')!=p['owner_token']:raise AppError('repository_identity','实验身份标记不匹配，未操作仓库。',409)
        dot=path/'.git'
        if dot.exists():
            if not dot.is_dir() or dot.is_symlink():raise AppError('repository_identity','.git不是本实验的独立目录。',409)
            if p.get('git_identity') and [dot.stat().st_dev,dot.stat().st_ino]!=p['git_identity']:
                raise AppError('repository_identity','Git内部目录被替换，未接管。',409)
            owner=dot/'careergym-owner'
            if not owner.is_file() or owner.read_text(encoding='utf-8')!=p['owner_token']:raise AppError('repository_identity','Git仓库已被替换或不属于本实验。',409)
            config=(dot/'config').read_text(encoding='utf-8')
            # This lesson creates only git-init core settings. External config can run filters/hooks.
            import configparser
            cp=configparser.RawConfigParser()
            try:cp.read_string(config)
            except configparser.Error:raise AppError('unsafe_git_config','Git配置无法安全读取，原文件保留。',409)
            allowed={'repositoryformatversion','filemode','bare','logallrefupdates','ignorecase','precomposeunicode','symlinks'}
            if cp.sections()!=['core'] or any(k not in allowed for k in cp['core']) or cp.get('core','bare',fallback='false').lower()!='false':
                raise AppError('unsafe_git_config','仓库配置在课外改变，可能包含外部执行设置；未运行Git。保留原文件后人工核对。',409)
            if (dot/'commondir').exists() or (dot/'objects'/'info'/'alternates').exists():raise AppError('repository_identity','仓库引用外部对象目录，未接管。',409)
        return path

    def _env(self):
        env={k:v for k,v in os.environ.items() if not k.startswith('GIT_') and k not in {'PYTHONPATH','PYTHONHOME'}}
        env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_SYSTEM=str(self.empty_config),GIT_CONFIG_GLOBAL=str(self.empty_config),
                   GIT_TERMINAL_PROMPT='0',GIT_ALLOW_PROTOCOL='file',GIT_NO_REPLACE_OBJECTS='1',LC_ALL='C.UTF-8',PYTHONDONTWRITEBYTECODE='1')
        return env

    def _cmd(self,args,cwd,commands,timeout=None):
        if self.closed.is_set():raise AppError('server_closing','Git工作区正在关闭。',503)
        start=time.monotonic();record={'argv':[str(x) for x in args],'cwd':str(cwd),'started_at':now(),'stdout':'','stderr':'','returncode':None,'timed_out':False}
        try:
            p=subprocess.Popen([str(x) for x in args],cwd=cwd,env=self._env(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=os.name=='posix')
            with self.process_lock:self.processes.add(p)
            try:
                out,err=p.communicate(timeout=timeout or self.timeout)
            except subprocess.TimeoutExpired:
                self._kill(p);out,err=p.communicate();record['timed_out']=True
            finally:
                with self.process_lock:self.processes.discard(p)
            record.update(stdout=out[:64000].decode('utf-8','replace'),stderr=err[:64000].decode('utf-8','replace'),returncode=p.returncode,output_truncated=len(out)>64000 or len(err)>64000)
        except OSError as exc:record.update(stderr=str(exc),returncode=None)
        record['duration_ms']=round((time.monotonic()-start)*1000);commands.append(record)
        return record

    def _git(self,path,args,commands):
        if self.hooks.is_symlink() or any(self.hooks.iterdir()):raise AppError('unsafe_git_hooks','禁用钩子的专用目录被修改，未执行命令。',409)
        if self.empty_config.is_symlink() or self.empty_config.read_text()!='':raise AppError('unsafe_git_config','空配置文件被修改，未执行命令。',409)
        if not self.git:raise AppError('git_unavailable','没有找到Git命令。文件和草稿保留，安装Git后重新打开。',503)
        return self._cmd([self.git,'-c','core.hooksPath='+str(self.hooks),'-c','core.fsmonitor=false','-c','core.autocrlf=false','-c','core.eol=lf','-c','core.attributesFile='+str(self.empty_config),'-c','diff.external=','-c','user.name=CareerGym Learner','-c','user.email=learner@example.invalid','--no-pager',*args],path,commands)

    def _text_files(self,p,path):
        names=sorted({*p['known_files'],*([f.relative_to(path).as_posix() for f in path.rglob('*') if f.is_file() and '.git' not in f.relative_to(path).parts and f.name!='.careergym-id'])})
        if len(names)>100:raise AppError('file_limit','实验目录文件过多，未读取。')
        files={}
        for name in names:
            f=path/name
            if f.is_file():
                if f.stat().st_size>MAX_TEXT:raise AppError('file_limit','实验文件过大，未覆盖：'+name)
                try:files[name]=f.read_text(encoding='utf-8')
                except UnicodeError:raise AppError('file_encoding','实验包含非UTF-8文件，未覆盖：'+name)
        return files

    def _inspect(self,p,commands):
        try:return self._inspect_unchecked(p,commands)
        except (OSError,UnicodeError) as exc:
            raise AppError('repository_unreadable','仓库文件或配置暂时无法读取，保留现场并重新核对。',409) from exc

    def _inspect_unchecked(self,p,commands):
        path=self._safe_repo(p);files=self._text_files(p,path)
        if not (path/'.git').exists():
            return {'initialized':False,'status':'尚未初始化Git；当前只有真实文件。','diff':'','cached_diff':'','log':'','head':None,'tracked':[],'ignored':[],'files':files,'file_states':[{'path':n,'worktree':t,'index':None,'head':None} for n,t in files.items()], 'digest':digest({'files':files,'head':None})}
        result={}
        for name,args in [('status',['status','--short','--untracked-files=all']),('diff',['diff','--no-ext-diff','--no-textconv','--']),('cached_diff',['diff','--cached','--no-ext-diff','--no-textconv','--']),('log',['log','--format=%h %s','-12']),('head',['rev-parse','--verify','HEAD']),('tracked',['ls-files']),('ignored',['ls-files','--others','--ignored','--exclude-standard'])]:
            rec=self._git(path,args,commands);result[name]=rec['stdout'].rstrip('\n')
            if name not in {'head','log'} and rec['returncode']!=0:raise AppError('git_inspection','Git状态读取失败，未将旧结果作为当前事实。',409)
        result['head']=result['head'] or None;result['tracked']=result['tracked'].splitlines();result['ignored']=result['ignored'].splitlines();result['initialized']=True
        views=[]
        for name,text in files.items():
            row={'path':name,'worktree':text,'index':None,'head':None}
            if name in result['tracked']:
                row['index']=self._git(path,['show',':'+name],commands)['stdout']
                if result['head']:
                    item=self._git(path,['show','HEAD:'+name],commands)
                    if item['returncode']==0:row['head']=item['stdout']
            views.append(row)
        result['files']=files;result['file_states']=views
        result['digest']=digest({k:result[k] for k in ('head','status','diff','cached_diff','tracked','files')})
        return result

    def _apply_inspection(self,p,inspection):
        old=p.get('inspection',{}).get('digest')
        if old and old!=inspection['digest'] and p.get('last_result'):
            p['last_result']['stale']=True;p['status']='needs_recheck'
        if old and old!=inspection['digest'] and p.get('validation'):
            p['validation']['stale']=True;p['status']='needs_recheck'
        p['inspection']=inspection;p['files']=inspection['files']

    def get_state(self):
        with self.lock:return copy.deepcopy(self.state)

    def bootstrap(self):
        with self.lock:
            state=copy.deepcopy(self.state);changed=False
            for p in state['projects'].values():
                try:
                    inspection=self._inspect(p,[])
                    if inspection['digest']!=p.get('inspection',{}).get('digest'):
                        self._apply_inspection(p,inspection);changed=True
                    if p.pop('read_error',None) is not None:changed=True
                except AppError as exc:
                    p['read_error']={'code':exc.code,'message':exc.message};p['status']='needs_recheck'
                    if p.get('validation'):p['validation']['stale']=True
                    if p.get('last_result'):p['last_result']['stale']=True
                    changed=True
            if changed:state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),'lesson':copy.deepcopy(git_lesson.LESSON),'version':VERSION,
                    'environment':{'available':bool(self.git),'git_path':self.git,'status':'ready' if self.git else 'blocked','message':'真实本地Git；不访问远程、不修改全局身份。' if self.git else '找不到Git，准备文件可继续，实作尚未执行。','workspace':str(self.root)}}

    def prepare(self,payload):
        with self.lock:
            self._check(payload);variant='inventory' if payload.get('variant')=='inventory' else 'orders'
            return self._prepare(variant)

    def new_task(self,payload):
        with self.lock:self._check(payload);return self._prepare('inventory')

    def _prepare(self,variant):
        self._validate_roots()
        d=definition(variant);pid='git-'+secrets.token_hex(6);path=self.labs/pid;path.mkdir()
        token=secrets.token_urlsafe(32);atomic_write(path/'.careergym-id',token)
        files={'README.md':d['readme'],d['program_file']:d['program'],d['data_file']:d['seed_data'],'.gitignore':'# 在这里填写本机文件和运行产物的忽略规则\n','.env':'TRAINING_ONLY_TOKEN=NOT_A_REAL_SECRET\n'}
        for name,text in files.items():atomic_write(path/name,text)
        p={'id':pid,'title':'库存资料变更与交接' if variant=='inventory' else '订单资料变更与交接','variant':variant,'path':str(path),'owner_root':str(self.root),'owner_token':token,
           'directory_identity':[path.stat().st_dev,path.stat().st_ino],'stage':'prepare','revision':0,'files':files,'known_files':list(files),'editable_files':['README.md','.gitignore',d['data_file']],
           'data_file':d['data_file'],'program_file':d['program_file'],'change_request':d['change_request'],'baseline_result':d['baseline_result'],'expected_result':d['expected_result'],
           'selected_file':'README.md','prediction':'','explanation':'','commit_message':'','help_level':0,'answer_viewed':False,'status':'draft','last_result':None,'validation':None,'created_at':now(),'saved_at':now()}
        self._apply_inspection(p,self._inspect(p,[]));state=copy.deepcopy(self.state);state['projects'][pid]=p;state['active_project']=pid;state['stage']='prepare';state['revision']+=1;self._persist(state)
        return {'state':self.get_state(),'project':copy.deepcopy(p)}

    def _sync_before_write(self,p):
        inspected=self._inspect(p,[])
        if inspected['digest']!=p['inspection']['digest']:
            state=copy.deepcopy(self.state);target=state['projects'][p['id']];self._apply_inspection(target,inspected);state['revision']+=1;self._persist(state)
            raise AppError('external_change','仓库在页面之外发生变化，已读取新事实但没有覆盖你的页面稿。请比较后再保存。',409,{'state':self.get_state()})

    def save(self,payload):
        with self.lock:
            self._check(payload);state=copy.deepcopy(self.state);p=None
            allowed={s['id'] for s in git_lesson.STEPS}|{'welcome','history'}
            if 'stage' in payload:
                if payload['stage'] not in allowed:raise AppError('invalid_stage','未知Git学习步骤。')
                state['stage']=payload['stage']
            if 'active_project' in payload:self._project(payload['active_project']);state['active_project']=payload['active_project']
            if 'project' in payload:
                patch=payload['project']
                if not isinstance(patch,dict):raise AppError('invalid_project','项目草稿需要对象。')
                p=self._project(patch.get('id'),state);self._sync_before_write(self._project(p['id']));path=self._safe_repo(p)
                for key in ['prediction','explanation','commit_message','selected_file','stage']:
                    if key in patch:
                        if not isinstance(patch[key],str) or len(patch[key])>4000:raise AppError('invalid_text','草稿文字需要不超过4000字符。')
                        if key=='stage' and patch[key] not in allowed:raise AppError('invalid_stage','未知学习步骤。')
                        if key=='selected_file' and patch[key] not in p['files']:raise AppError('invalid_file','文件不存在。')
                        p[key]=patch[key]
                changes=patch.get('files',{})
                if not isinstance(changes,dict):raise AppError('invalid_files','文件修改需要字典。')
                for name,text in changes.items():
                    if name not in p['editable_files'] or not isinstance(text,str) or len(text)>MAX_TEXT:raise AppError('invalid_file','只能编辑列出的README、数据CSV和.gitignore，且文本不超过50000字符。')
                for name,text in changes.items():atomic_write(path/name,text)
                self._apply_inspection(p,self._inspect(p,[]));p['revision']+=1;p['saved_at']=now()
            state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),**({'project':copy.deepcopy(p)} if p else {})}

    def help(self,payload):
        with self.lock:
            self._check(payload);level=payload.get('level')
            if type(level) is not int or level not in (1,2,3):raise AppError('invalid_help','帮助级别需要1、2或3。')
            state=copy.deepcopy(self.state);p=self._project(payload.get('project_id'),state);p['help_level']=max(p['help_level'],level);p['answer_viewed']=p['answer_viewed'] or level==3;state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),'content':{'title':f'第{level}级帮助','text':git_lesson.HINTS[level-1]}}

    def _good(self,record):
        return record['returncode']==0 and not record['timed_out'] and not record.get('output_truncated')

    def _run_report(self,p,path,commands):
        d=definition(p['variant'])
        if (path/d['program_file']).read_text(encoding='utf-8')!=d['program']:raise AppError('provided_code_changed','提供的报告程序被修改；本课不执行替换后的代码。保留你的修改，先核对程序来源。',409)
        for part in path.rglob('*'):
            if part.is_symlink():raise AppError('unsafe_path','运行目录包含符号链接，未执行。',409)
        rec=self._cmd([sys.executable,'-I',d['program_file'],d['data_file']],path,commands)
        actual=None
        if self._good(rec):
            try:actual=json.loads(rec['stdout'])
            except ValueError:pass
        return actual,rec

    def action(self,payload):
        with self.lock:
            self._check(payload);p=self._project(payload.get('project_id'));path=self._safe_repo(p)
            action=payload.get('action')
            if action not in {'init','inspect','stage','unstage','commit','run','verify','ignore_demo'}:raise AppError('invalid_action','未知Git动作。')
            if action not in {'inspect'}:self._sync_before_write(p)
            paths=payload.get('paths',[])
            if action in {'stage','unstage'}:
                if not isinstance(paths,list) or not paths or any(not isinstance(n,str) or n not in p['known_files'] for n in paths) or len(set(paths))!=len(paths):raise AppError('invalid_paths','请明确选择本项目内的文件，不接受额外路径或命令参数。')
            message=payload.get('message',p.get('commit_message',''))
            if action=='commit' and (not isinstance(message,str) or not message.strip() or len(message)>500 or '\x00' in message):raise AppError('commit_message','请写一条不超过500字符的提交目的。')
            if action not in {'init','run','ignore_demo','inspect'} and not (path/'.git').exists():raise AppError('git_not_initialized','请先初始化本实验Git仓库。')
            commands=[];attempt={'id':secrets.token_hex(12),'project_id':p['id'],'action':action,'created_at':now(),'status':'running','stale':False,'commands':commands,'input_digest':p['inspection']['digest'],'help_level':p['help_level'],'answer_viewed':p['answer_viewed'],'prediction':p['prediction'],'explanation':p['explanation'],'message':''}
            state=copy.deepcopy(self.state);state['projects'][p['id']]['inflight']=copy.deepcopy(attempt);state['revision']+=1;self._persist(state)
            try:
                if action=='init':
                    if (path/'.git').exists():raise AppError('already_initialized','这个实验已初始化，不重复创建仓库。')
                    rec=self._git(path,['init','--initial-branch=main'],commands)
                    if self._good(rec):
                        atomic_write(path/'.git'/'careergym-owner',p['owner_token'])
                        p['git_identity']=[(path/'.git').stat().st_dev,(path/'.git').stat().st_ino]
                        with (path/'.git'/'info'/'exclude').open('a',encoding='utf-8') as f:f.write('\n.careergym-id\n')
                    attempt['status']='completed' if self._good(rec) else 'incomplete'
                elif action=='inspect':attempt['status']='completed'
                elif action in {'stage','unstage'}:
                    if action=='stage':args=['add','--',*paths]
                    elif p['inspection']['head']:args=['restore','--staged','--',*paths]
                    else:args=['rm','--cached','--ignore-unmatch','--',*paths]
                    rec=self._git(path,args,commands);attempt['status']='completed' if self._good(rec) else 'failed'
                elif action=='commit':
                    rec=self._git(path,['commit','-m',message.strip(),'--no-gpg-sign'],commands);attempt['status']='completed' if self._good(rec) else 'failed';attempt['commit_message']=message.strip()
                elif action=='run':
                    actual,rec=self._run_report(p,path,commands);attempt.update(actual=actual,expected=p['expected_result'],status='completed' if self._good(rec) else 'failed',message='这是当前文件的实际运行，不等于提交或交付验收。')
                elif action=='verify':self._verify(p,attempt,commands)
                elif action=='ignore_demo':self._ignore_demo(p,attempt,commands)
            except AppError as exc:attempt.update(status='incomplete' if exc.status==503 else 'failed',message=exc.message,error_code=exc.code)
            except Exception as exc:attempt.update(status='incomplete',message='本次操作未能确认完成；保留现场，先检查当前状态再决定下一步。',error_code=type(exc).__name__)
            attempt['finished_at']=now()
            if any(c['timed_out'] for c in commands):attempt['status']='incomplete';attempt['message']='命令超时，结果未确认；先检查仓库，不自动重放。'
            state=copy.deepcopy(self.state);target=state['projects'][p['id']];target.pop('inflight',None)
            if p.get('git_identity'):target['git_identity']=p['git_identity']
            try:self._apply_inspection(target,self._inspect(target,commands));attempt['output_digest']=target['inspection']['digest']
            except AppError as exc:target['read_error']={'code':exc.code,'message':exc.message};attempt['status']='incomplete';attempt['message']=exc.message
            if not attempt['message']:attempt['message']='命令已返回；请查看真实差异与输出。' if attempt['status']=='completed' else '命令未完成要求，原文件和记录保留。'
            if action=='verify':
                if attempt['status']=='passed' and attempt.get('output_digest')!=attempt.get('verified_digest'):
                    attempt.update(status='incomplete',stale=True,message='验收期间仓库发生变化；固定提交记录保留，但当前状态需要重新检查。')
                target['validation']=copy.deepcopy(attempt)
                target['status']='passed' if attempt['status']=='passed' else 'needs_recheck'
            target['last_result']=copy.deepcopy(attempt)
            target['revision']+=1;state['history'].append(copy.deepcopy(attempt));state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),'project':copy.deepcopy(target),'attempt':copy.deepcopy(attempt)}

    @staticmethod
    def _csv_equal(a,b):
        try:return list(csv.DictReader(io.StringIO(a)))==list(csv.DictReader(io.StringIO(b)))
        except (csv.Error,TypeError):return False

    def _tree(self,path,sha,commands):
        rec=self._git(path,['ls-tree','-r','--name-only',sha],commands)
        if not self._good(rec):return None
        files={}
        for name in rec['stdout'].splitlines():
            if name.startswith('/') or '..' in Path(name).parts or len(files)>30:return None
            data=self._git(path,['show',sha+':'+name],commands)
            if not self._good(data):return None
            files[name]=data['stdout']
        return files

    def _verify(self,p,a,commands):
        path=self._safe_repo(p);d=definition(p['variant']);i=self._inspect(p,commands);checks=[]
        def check(name,ok,detail):checks.append({'name':name,'passed':bool(ok),'detail':detail})
        tracked=set(i['tracked']);required={'README.md','.gitignore',d['program_file'],d['data_file']}
        check('required_files',required==tracked,'README、程序、数据与忽略规则都要进入当前提交。')
        check('no_local_artifacts',not any(n=='.env' or n.startswith('output/') or n=='.careergym-id' for n in tracked),'本机假秘密、运行产物及工作区标记不应被跟踪。')
        index_flags=self._git(path,['ls-files','-v'],commands)
        flags_ok=self._good(index_flags) and all(line.startswith('H ') for line in index_flags['stdout'].splitlines())
        tree_matches=all(n in i['files'] and any(v['path']==n and v['worktree']==v['index']==v['head'] for v in i['file_states']) for n in tracked)
        check('clean_worktree',not i['status'].strip() and not i['diff'] and not i['cached_diff'] and flags_ok and tree_matches,'工作区、索引和HEAD内容必须一致；不接受assume-unchanged/skip-worktree隐藏修改。')
        check('no_training_marker_in_index',all('NOT_A_REAL_SECRET' not in (v['index'] or '') and 'TRAINING_ONLY_TOKEN=' not in (v['index'] or '') for v in i['file_states']),'暂存内容不能包含本实验的固定假凭据标记；这不是一般秘密检测器。')
        rules=self._git(path,['check-ignore','.env','output/report.json'],commands)
        check('ignore_rules',self._good(rules) and set(rules['stdout'].splitlines())=={'.env','output/report.json'},'两种本机文件须被真实Git忽略规则排除。')
        revs=self._git(path,['rev-list','--reverse','HEAD'],commands);shas=revs['stdout'].splitlines() if self._good(revs) else []
        check('commits',2<=len(shas)<=100,'需要先交付可运行原始数据，再交付数据修订；允许中间的小提交。')
        latest=self._tree(path,i['head'],commands) if i['head'] else None
        check('final_tree',latest and required.issubset(latest) and latest[d['program_file']]==d['program'] and self._csv_equal(latest[d['data_file']],d['target_data']),'最终提交包含规定的新数据和提供的程序；不使用工作区未提交内容。')
        baseline_sha=None;baseline_tree=None;history_safe=bool(shas) and len(shas)<=100
        for sha in shas if len(shas)<=100 else []:
            tree=latest if sha==i['head'] else self._tree(path,sha,commands)
            history_safe=history_safe and bool(tree) and set(tree).issubset(required) and not any('NOT_A_REAL_SECRET' in text or 'TRAINING_ONLY_TOKEN=' in text for text in (tree or {}).values())
            if sha!=i['head'] and baseline_sha is None and tree and required.issubset(tree) and tree[d['program_file']]==d['program'] and self._csv_equal(tree[d['data_file']],d['seed_data']):
                baseline_sha=sha;baseline_tree=tree
        check('history_boundary',history_safe,'提交历史也不能包含.env、运行产物、额外文件或本实验固定假凭据标记；最终删除不会抹去过去提交。')
        check('baseline_commit',baseline_sha is not None,'历史中需要一个完整原始可运行版本，不要求它恰好是根提交。')
        changed=bool(latest and baseline_tree and latest.get('README.md','').strip()!=baseline_tree['README.md'].strip() and len(latest.get('README.md','').strip())>=30 and d['program_file'] in latest.get('README.md',''))
        check('handoff_change',changed,'后续提交需要实际修改README交接说明；自动核对只能证明有改动与运行入口，不能评分说明质量。')
        messages=[]
        if baseline_sha and i['head']:
            messages=[self._git(path,['show','-s','--format=%B',sha],commands)['stdout'].strip() for sha in [baseline_sha,i['head']]]
        check('commit_intent',len(messages)==2 and all(messages) and messages[0]!=messages[1],'两次交付的提交说明应不同；目的是否清楚仍需阅读差异和说明。')
        check('ignore_demo',any(e.get('project_id')==p['id'] and e.get('action')=='ignore_demo' and e.get('status')=='completed' for e in self.state['history']),'需要先观察独立的已跟踪文件忽略反例；演示不计独立能力。')
        a.update(checks=checks,verified_digest=i['digest'],commit=i['head'],baseline_commit=baseline_sha,expected=d['expected_result'],actual=None)
        if all(c['passed'] for c in checks):
            target=self.root/'checkouts'/a['id'];target.parent.mkdir(exist_ok=True)
            cloned=self._git(self.root,['clone','--no-local','--no-hardlinks','--no-checkout','--',str(path),str(target)],commands)
            if self._good(cloned):
                selected=self._git(target,['checkout','--detach',i['head']],commands)
                if self._good(selected):
                    read_head=self._git(target,['rev-parse','HEAD'],commands)['stdout'].strip()
                    clone_ignore=self._git(target,['check-ignore','.env','output/report.json'],commands)
                    check('portable_ignore_rules',self._good(clone_ignore) and set(clone_ignore['stdout'].splitlines())=={'.env','output/report.json'},'新检出目录也必须忽略两类本机文件；原仓库.git/info/exclude不能替代已提交.gitignore。')
                    actual,ran=self._run_report(p,target,commands)
                    a.update(checkout_path=str(target),checkout_commit=read_head,actual=actual)
                    check('fixed_checkout_run',read_head==i['head'] and self._good(ran) and actual==d['expected_result'],'固定提交在另一个新目录实际运行并返回目标数据。')
                else:check('fixed_checkout_run',False,'固定SHA检出失败。')
            else:check('fixed_checkout_run',False,'新目录clone失败。')
        a['status']='passed' if all(c['passed'] for c in checks) else 'failed'
        a['message']='本次Git资料交付检查通过；没有自动认证理解、独立编程或长期掌握。' if a['status']=='passed' else '本次交付尚未满足全部条件；请按未通过的检查修正，不删除旧记录。'

    def _ignore_demo(self,p,a,commands):
        path=self.root/'demonstrations'/a['id'];path.mkdir(parents=True)
        init=self._git(path,['init','--initial-branch=main'],commands)
        if not self._good(init):a.update(status='failed',message='独立反例仓库初始化失败。');return
        atomic_write(path/'tracked.txt','first version\n');self._git(path,['add','--','tracked.txt'],commands);committed=self._git(path,['commit','-m','Record a synthetic tracked file','--no-gpg-sign'],commands)
        atomic_write(path/'.gitignore','tracked.txt\n');atomic_write(path/'tracked.txt','changed after ignore\n')
        tracked=self._git(path,['ls-files','--','tracked.txt'],commands);diff=self._git(path,['diff','--no-ext-diff','--no-textconv','--','tracked.txt'],commands)
        ok=self._good(committed) and self._good(tracked) and tracked['stdout'].strip()=='tracked.txt' and 'changed after ignore' in diff['stdout']
        a.update(status='completed' if ok else 'failed',demonstration_path=str(path),actual={'still_tracked':tracked['stdout'].strip()=='tracked.txt','diff':diff['stdout']},message='这是独立教学反例：加入.gitignore后，已跟踪文件仍在索引里，diff仍有真实变化。主实验文件未修改；观察演示不等于独立掌握。')

    def get_attempt(self,attempt_id):
        with self.lock:
            for a in self.state['history']:
                if a['id']==attempt_id:return {'attempt':copy.deepcopy(a)}
            raise AppError('attempt_not_found','没有找到这次Git记录。',404)

    def export(self):
        return {'version':VERSION,'exported_at':now(),'state':self.get_state(),'notice':'本机Git学习记录，含合成实验路径；不代表真人教学效果。'}
