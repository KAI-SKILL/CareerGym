"""Durable SQL learning workflow with real SQLite evidence and versioned drafts."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time

from engine import AppError, atomic_write, now
import sql_data
import sql_lesson
from sql_executor import execute_query

VERSION='3.8.0-portfolio'
MAX_SQL=50_000
MAX_NOTE=20_000

def typed_equal(actual,expected):
    if isinstance(expected,dict):
        return isinstance(actual,dict) and set(actual)==set(expected) and all(typed_equal(actual[k],v) for k,v in expected.items())
    if isinstance(expected,list):
        return isinstance(actual,list) and len(actual)==len(expected) and all(typed_equal(a,e) for a,e in zip(actual,expected))
    return type(actual) is type(expected) and actual==expected

def draft_fingerprint(task,snapshot_version):
    fields={k:task[k] for k in ('sql','snapshot_id','threshold','prediction','explanation','prediction_submitted')}
    fields['snapshot_version']=snapshot_version
    return hashlib.sha256(json.dumps(fields,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

class SqlEngine:
    def __init__(self,root,timeout=1.5):
        self.root=Path(root).resolve()/'sql'
        self.root.mkdir(parents=True,exist_ok=True)
        self.state_path=self.root/'state.json'
        self.lock=threading.RLock()
        self.closed=threading.Event()
        self.running=set()
        self.timeout=timeout
        self.snapshots={}
        self.definitions={step['id']:step for step in sql_lesson.STEPS}
        for sid in sql_data.VARIANTS+['B','C']:
            self._ensure_snapshot(sid)
        if self.state_path.exists():
            try:
                self.state=json.loads(self.state_path.read_text(encoding='utf-8'))
                if self.state.get('schema_version')!=1:raise ValueError('不支持的SQL记录版本')
                for task in self.state['tasks'].values():self._ensure_snapshot(task['snapshot_id'])
            except (ValueError,KeyError,OSError) as exc:
                raise RuntimeError(f'不能读取SQL学习记录；没有覆盖草稿：{self.state_path}。{exc}') from exc
        else:
            tasks={step['id']:self._new_task(step) for step in sql_lesson.STEPS}
            self.state={'schema_version':1,'revision':0,'stage':'welcome','active_task':next(iter(tasks)),
                        'diagnostic':{},'tasks':tasks,'history':[],'created_at':now(),'saved_at':now()}
            self._persist(self.state)

    def _ensure_snapshot(self,sid):
        if sid not in self.snapshots:self.snapshots[sid]=sql_data.create_snapshot(self.root/'databases',sid)
        return self.snapshots[sid]

    def _new_task(self,definition,task_id=None,snapshot_id=None,title=None):
        sid=snapshot_id or definition.get('snapshot_id','base')
        self._ensure_snapshot(sid)
        kind=definition.get('kind','step')
        return {'id':task_id or definition['id'],'lesson_id':definition['id'],
                'title':title or definition['title'],'kind':kind,
                'sql':'' if kind=='construction' else definition.get('starter_sql',''),
                'snapshot_id':sid,'threshold':definition.get('threshold',0),
                'allowed_snapshot_ids':sql_data.VARIANTS[:] if kind=='robustness' else [sid],
                'prediction':'','explanation':'','prediction_submitted':False,'prediction_history':[], 'reflection_history':[],
                'revision':0,'status':'draft','help_level':0,'answer_viewed':False,'feedback_help':False,
                'last_result':None,'created_at':now(),'saved_at':now()}

    def _persist(self,state):
        state['saved_at']=now()
        atomic_write(self.state_path,json.dumps(state,ensure_ascii=False,indent=2))
        self.state=state

    def _task(self,task_id,state=None):
        if not isinstance(task_id,str):raise AppError('task_not_found','任务编号需要文本。',404)
        task=(state or self.state)['tasks'].get(task_id)
        if task is None:raise AppError('task_not_found','没有找到这道SQL任务。',404)
        return task

    def _public_snapshots(self):
        allowed=set(sql_data.VARIANTS+['B'])
        allowed.update(t['snapshot_id'] for t in self.state['tasks'].values())
        return {sid:sql_data.public_snapshot(self.snapshots[sid]) for sid in self.snapshots if sid in allowed}

    def get_state(self):
        with self.lock:return copy.deepcopy(self.state)

    def bootstrap(self):
        with self.lock:
            return {'state':self.get_state(),'lesson':copy.deepcopy(sql_lesson.LESSON),
                    'snapshots':self._public_snapshots(),'version':VERSION,
                    'environment':{'engine':'SQLite','sqlite_version':sqlite3.sqlite_version,
                                   'database_path':str(self.root/'databases'),
                                   'workspace':str(self.root),'read_only':True,'postgresql_verified':False}}

    def save(self,payload):
        with self.lock:
            if self.closed.is_set():raise AppError('server_closing','SQL工作区正在关闭。',503)
            if type(payload.get('expected_revision')) is not int or payload['expected_revision']!=self.state['revision']:
                raise AppError('version_conflict','另一页已保存了新版本。请保留当前内容并比较两份草稿。',409,{'state':self.get_state()})
            state=copy.deepcopy(self.state)
            if 'stage' in payload:
                if not isinstance(payload['stage'],str) or len(payload['stage'])>80:raise AppError('invalid_stage','学习步骤不正确。')
                state['stage']=payload['stage']
            if 'active_task' in payload:
                self._task(payload['active_task'],state);state['active_task']=payload['active_task']
            if 'diagnostic' in payload:
                if not isinstance(payload['diagnostic'],dict) or len(json.dumps(payload['diagnostic'],ensure_ascii=False))>MAX_NOTE:
                    raise AppError('invalid_diagnostic','先修检查记录不正确或过长。')
                state['diagnostic']=copy.deepcopy(payload['diagnostic'])
            if 'task' in payload:
                patch=payload['task']
                if not isinstance(patch,dict):raise AppError('invalid_task','草稿格式不正确。')
                task=self._task(patch.get('id'),state)
                before=copy.deepcopy(task)
                for name,limit in [('sql',MAX_SQL),('prediction',MAX_NOTE),('explanation',MAX_NOTE)]:
                    if name in patch:
                        if not isinstance(patch[name],str) or len(patch[name])>limit:raise AppError('text_limit',f'{name}需要文本且不能超过{limit}个字符。')
                        task[name]=patch[name]
                if 'snapshot_id' in patch:
                    if patch['snapshot_id'] not in task['allowed_snapshot_ids']:raise AppError('invalid_snapshot','此任务不能使用该数据快照。')
                    task['snapshot_id']=patch['snapshot_id']
                if 'threshold' in patch:
                    if type(patch['threshold']) is not int or not 0<=patch['threshold']<=100000:
                        raise AppError('invalid_threshold','门槛需要0至100000的整数分。')
                    task['threshold']=patch['threshold']
                prediction_changed=any(task[k]!=before[k] for k in ['prediction','snapshot_id','threshold'])
                if prediction_changed:task['prediction_submitted']=False
                if 'prediction_submitted' in patch:
                    if type(patch['prediction_submitted']) is not bool:raise AppError('invalid_prediction','预测提交标记不正确。')
                    if patch['prediction_submitted']:
                        if not task['prediction'].strip():raise AppError('prediction_required','请先写下你的预测；预测不必正确。')
                        task['prediction_submitted']=True
                        entry={'prediction':task['prediction'],'explanation':task['explanation'],'revision':task['revision'],'snapshot_id':task['snapshot_id'],
                               'snapshot_version':self.snapshots[task['snapshot_id']]['version'],
                               'threshold':task['threshold'],'created_at':now()}
                        task['prediction_history'].append(entry)
                    elif not prediction_changed:
                        # Turning off an acknowledgement cannot erase its history.
                        task['prediction_submitted']=False
                if task['explanation']!=before['explanation'] and task['explanation'].strip():
                    task.setdefault('reflection_history',[]).append({'explanation':task['explanation'],
                        'snapshot_id':task['snapshot_id'],'threshold':task['threshold'],'created_at':now()})
                material_changed=any(task[k]!=before[k] for k in ['sql','snapshot_id','threshold'])
                evidence_changed=any(task[k]!=before[k] for k in ['prediction','explanation','prediction_submitted'])
                if material_changed or evidence_changed:
                    task['revision']+=1
                    task['status']='needs_recheck' if task['last_result'] else 'draft'
                    if task['last_result']:task['last_result']['stale']=True
                if patch.get('prediction_submitted') is True:
                    task['prediction_history'][-1]['revision']=task['revision']
                task['saved_at']=now()
            state['revision']+=1
            self._persist(state)
            return {'state':self.get_state()}

    def help(self,task_id,level):
        if type(level) is not int or level not in (1,2,3):raise AppError('invalid_help','帮助级别需要1、2或3。')
        with self.lock:
            state=copy.deepcopy(self.state);task=self._task(task_id,state);lesson_id=task['lesson_id']
            task['help_level']=max(task['help_level'],level)
            if level==3:task['answer_viewed']=True
            content={'title':f'第{level}级帮助','text':sql_lesson.HINTS[lesson_id][level-1]}
            if level==3:content['sql']=sql_lesson.REFERENCES[lesson_id]
            state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),'content':content}

    def new_task(self):
        with self.lock:
            state=copy.deepcopy(self.state)
            count=sum(t['kind']=='construction' for t in state['tasks'].values())+1
            sid='C' if count==2 else f'N-{count}'
            task_id='build-C' if count==2 else f'build-{count}'
            task=self._new_task(self.definitions['build-B'],task_id,sid,f'新需求{sid}：从空白查询开始')
            task['threshold']=4500 if sid=='C' else sql_data.construction_thresholds(sid)[-2]
            state['tasks'][task_id]=task;state['active_task']=task_id;state['stage']='workbench'
            state['revision']+=1;self._persist(state)
            return {'state':self.get_state(),'task_id':task_id,'snapshots':self._public_snapshots()}

    def _cases(self,task,mode):
        selected=(task['snapshot_id'],task['threshold'],'当前数据与参数')
        if mode=='run':return [selected]
        self._ensure_snapshot('H-92')
        lesson_id=task['lesson_id'];cases=[selected]
        if task['kind']=='construction':
            cases.extend((task['snapshot_id'],n,f'{task["snapshot_id"]}门槛{n}分') for n in sql_data.construction_thresholds(task['snapshot_id']))
            # Different identities and amounts: reject hard-coded customers without
            # using the next public C instance as the hidden-answer fixture.
            sid='H-91';self._ensure_snapshot(sid)
            cases.extend((sid,n,f'不同客户与金额·门槛{n}分') for n in sql_data.construction_thresholds(sid))
        elif lesson_id in {'report','robustness'}:
            cases.extend((sid,task['threshold'],self.snapshots[sid]['title']) for sid in sql_data.VARIANTS)
            cases.append(('H-92',task['threshold'],'重新编号与金额变化'))
        elif lesson_id=='parameter':
            cases.extend(('base',n,f'单价门槛{n}分') for n in [0,600,1500,5001])
            cases.append(('B',1500,'金额变化后按参数筛选'))
        elif lesson_id=='having':
            cases.extend(('base',n,f'分组后门槛{n}分') for n in [0,3500,3501,5001])
            cases.append(('B',3000,'金额变化后按组筛选'))
        else:
            sids={
                'select_paid':['paid105','all_pending','H-92'],
                'null_city':['H-92','same_name'],
                'line_total':['B','H-92'],
                'order_totals':['B','split_item'],
                'joined_rows':['split_item','B'],
                'paid_lines':['paid105','all_pending','split_item'],
                'left_on':['all_pending','new_customer','same_name'],
                'left_where':['all_pending','paid105','same_name'],
                'expanded_report':['all_pending','new_customer','split_item'],
            }.get(lesson_id,['B'])
            cases.extend((sid,task['threshold'],self.snapshots[sid]['title']) for sid in sids)
        unique=[];seen=set()
        for sid,n,title in cases:
            if (sid,n) not in seen:unique.append((sid,n,title));seen.add((sid,n))
        return unique

    def _check(self,task,sid,threshold,title):
        snap=self.snapshots[sid]
        expected=sql_data.expected_result(task['lesson_id'],sid,threshold)
        try:
            if hashlib.sha256(Path(snap['path']).read_bytes()).hexdigest()!=snap['file_sha256']:
                raise OSError('快照文件发生了改变，请使用未被修改的课程数据。')
        except OSError as exc:
            return {'name':title,'status':'incomplete','expected':expected,'actual':None,
                    'message':str(exc),'error':{'type':'SnapshotUnavailable','message':str(exc)},'elapsed_ms':0}
        result=execute_query(snap['path'],task['sql'],threshold,timeout=self.timeout,cancel_event=self.closed)
        actual={'columns':result['columns'],'rows':result['rows']} if result['status']=='ok' or result['columns'] else None
        try:
            if hashlib.sha256(Path(snap['path']).read_bytes()).hexdigest()!=snap['file_sha256']:
                raise OSError('执行期间数据快照发生改变；实际输出已保留，但不能归入原数据版本。')
        except OSError as exc:
            return {'name':title,'status':'incomplete','expected':expected,'actual':actual,
                    'message':str(exc),'error':{'type':'SnapshotChanged','message':str(exc)},
                    'elapsed_ms':result['elapsed_ms']}
        if result['status']!='ok':
            return {'name':title,'status':'incomplete' if result['status']=='incomplete' else 'failed',
                    'expected':expected,'actual':actual,'message':result['error']['message'],
                    'error':result['error'],'elapsed_ms':result['elapsed_ms']}
        equal=typed_equal(actual,expected)
        passed=equal and result['ordered']
        message='结果、列名、类型与排序符合这一步要求。' if passed else (
            '查询结果正确，但没有最外层ORDER BY；请明确结果顺序，不依赖数据库碰巧返回的顺序。' if equal and not result['ordered'] else
            '请逐格比较列名、行数、值、NULL与排序；本次返回与任务口径不同。')
        if not equal and actual and actual['columns']==expected['columns']:
            type_names={int:'整数',float:'浮点数',str:'文本',type(None):'NULL'}
            mismatch=None
            for row_number,(got,wanted) in enumerate(zip(actual['rows'],expected['rows']),1):
                for column,a,e in zip(expected['columns'],got,wanted):
                    if type(a) is not type(e):
                        mismatch=f'第{row_number}行的{column}应为{type_names.get(type(e),type(e).__name__)} {e!r}，实际是{type_names.get(type(a),type(a).__name__)} {a!r}。数值看起来相同也要保留正确类型。'
                        break
                if mismatch:break
            if mismatch:message=mismatch
        return {'name':title,'status':'passed' if passed else 'failed','expected':expected,
                'actual':actual,'message':message,'error':None,'elapsed_ms':result['elapsed_ms'],
                'ordered':result['ordered']}

    def _feedback(self,task,checks):
        failed=next((c for c in checks if c['status']!='passed'),None)
        if not failed:return []
        if failed['error']:
            if failed['status']=='incomplete':return ['这次检查未完成，不能判为通过或推断已经掌握。请查看实际数据库信息后重试。']
            return ['数据库报告的原始错误保留在下方。先对照三张表的字段名与查询结构，不要把语法问题当作统计结果。']
        actual=failed['actual'];expected=failed['expected']
        feedback=[failed['message']]
        if not actual:return feedback
        if actual['columns']!=expected['columns']:
            feedback.append('需要的结果列是：'+', '.join(expected['columns'])+'。实际列名见结果表；AS可以给结果列命名。')
        if task['lesson_id'] in {'report','robustness','build-B'} and actual['columns']==expected['columns']:
            found={r[0]:r for r in actual['rows'] if len(r)==4}
            missing=[r[0] for r in expected['rows'] if r[0] not in found]
            if missing:feedback.append('这次缺少客户编号：'+'、'.join(map(str,missing))+'。查看这些客户是否没有符合条件的订单，以及过滤条件放在哪一步。')
            for row in expected['rows']:
                got=found.get(row[0])
                if not got:continue
                if got[2]!=row[2]:
                    feedback.append(f'客户{row[0]}应有{row[2]}张已支付订单，实际为{got[2]!r}。连接后的行可能是明细；核对你数的是哪一种身份。')
                    break
            for row in expected['rows']:
                got=found.get(row[0])
                if got and got[3]!=row[3]:
                    feedback.append(f'客户{row[0]}应累计{row[3]}分，实际为{got[3]!r}。同额明细也要各自计入；NULL与0要按本题口径区分。')
                    break
        return feedback

    def run(self,task_id,mode='run'):
        if mode not in ('run','submit'):raise AppError('invalid_mode','请选择运行或提交检查。')
        with self.lock:
            if self.closed.is_set():raise AppError('server_closing','SQL工作区正在关闭。',503)
            current=self._task(task_id)
            if task_id in self.running:raise AppError('already_running','这道任务仍在执行，请等这次结果返回。',409)
            if not current['sql'].strip():raise AppError('sql_required','请先在编辑区写下SQL查询。')
            if current['kind']=='construction' and not current['prediction_submitted']:
                raise AppError('prediction_required','请先保存并提交当前数据与门槛的预测；预测错误也可以继续。')
            if current['kind']=='construction' and mode=='submit' and not current['explanation'].strip():
                raise AppError('explanation_required','请用一句话解释为什么阈值要比较每位客户的累计金额，再提交。')
            task=copy.deepcopy(current);version=self.snapshots[task['snapshot_id']]['version']
            fingerprint=draft_fingerprint(task,version)
            cases=self._cases(task,mode)
            self.running.add(task_id)
        try:
            start=time.monotonic();started_at=now();checks=[]
            for sid,threshold,title in cases:
                check=self._check(task,sid,threshold,title)
                check.update(snapshot_id=sid,snapshot_version=self.snapshots[sid]['version'],threshold=threshold)
                checks.append(check)
                if check['status']=='incomplete' or check['error']:
                    # The unchanged invalid SQL cannot meaningfully prove later cases.
                    break
            elapsed=round((time.monotonic()-start)*1000)
            status='incomplete' if any(c['status']=='incomplete' for c in checks) else ('passed' if all(c['status']=='passed' for c in checks) and len(checks)==len(cases) else 'failed')
            feedback=self._feedback(task,checks)
            kind={'robustness':'existing_query_robustness','construction':'new_query_construction'}.get(task['kind'],'step_check')
            if status=='passed':
                summary=('当前查询运行结果符合本步要求；运行不等于提交通过。' if mode=='run' else
                    ('已有查询经数据变化检查通过。' if task['kind']=='robustness' else
                     '新需求查询的多数据与阈值检查通过；解释已保存，尚未经人工评阅。' if task['kind']=='construction' else '本步骤的多输入检查通过。'))
            else:summary='本次检查未完成，请查看原因后重试。' if status=='incomplete' else '结果尚不符合任务要求；请查看具体差异。'
            with self.lock:
                state=copy.deepcopy(self.state);current=self._task(task_id,state)
                if feedback:current['feedback_help']=True
                task['help_level']=max(task['help_level'],current['help_level'])
                task['answer_viewed']=task['answer_viewed'] or current['answer_viewed']
                task['feedback_help']=task['feedback_help'] or current['feedback_help']
                stale=fingerprint!=draft_fingerprint(current,version)
                snapshot={k:copy.deepcopy(task[k]) for k in ('sql','snapshot_id','threshold','prediction','explanation','revision','help_level','answer_viewed','feedback_help')}
                snapshot.update(snapshot_version=version,prediction_submitted=task['prediction_submitted'],fingerprint=fingerprint)
                attempt={'id':secrets.token_hex(12),'task_id':task_id,'title':task['title'],'mode':mode,
                         'status':status,'summary':summary,'created_at':now(),'elapsed_ms':elapsed,'stale':stale,
                         'started_at':started_at,'finished_at':now(),'course_id':'sql',
                         'rule_version':'SQL-P01-v1','application_version':VERSION,
                         'actual':checks[0]['actual'],'expected':checks[0]['expected'],
                         'error':next((c['error'] for c in checks if c['error']),None),
                         'feedback':feedback,'checks':checks,'planned_checks':len(cases),
                         'snapshot':snapshot,'evidence_kind':kind,'engine':'SQLite','engine_version':sqlite3.sqlite_version,
                         'explanation_recorded':bool(task['explanation'].strip()),'explanation_verified':False,
                         'prediction_activity':{'submitted_snapshot_ids':sorted(set(p['snapshot_id'] for p in task['prediction_history'])),
                             'history':copy.deepcopy(task['prediction_history']),
                             'all_variants_submitted':all(sid in {p['snapshot_id'] for p in task['prediction_history']} for sid in sql_data.VARIANTS[1:])}}
                atomic_write(self.root/'attempts'/(attempt['id']+'.json'),json.dumps(attempt,ensure_ascii=False,indent=2))
                if not stale:current['last_result']=copy.deepcopy(attempt)
                current['status']='needs_recheck' if stale else ('passed' if mode=='submit' and status=='passed' else 'ran')
                state['history'].append({k:attempt[k] for k in ['id','task_id','title','mode','status','summary','created_at','evidence_kind','stale']})
                state['revision']+=1;self._persist(state)
                return {'state':self.get_state(),'attempt':attempt}
        finally:
            with self.lock:self.running.discard(task_id)

    def get_attempt(self,attempt_id):
        with self.lock:
            if not isinstance(attempt_id,str) or not any(a['id']==attempt_id for a in self.state['history']):
                raise AppError('attempt_not_found','没有找到这次SQL记录。',404)
            try:attempt=json.loads((self.root/'attempts'/(attempt_id+'.json')).read_text(encoding='utf-8'))
            except (OSError,ValueError) as exc:raise AppError('attempt_unavailable','这次记录文件无法读取；没有用其他结果替代。',500) from exc
            return {'attempt':attempt}

    def export(self):
        with self.lock:
            return {'version':VERSION,'exported_at':now(),'state':self.get_state(),
                    'snapshots':self._public_snapshots(),
                    'attempts':[self.get_attempt(row['id'])['attempt'] for row in self.state['history']]}

    def close(self):
        self.closed.set()
