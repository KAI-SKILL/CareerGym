"""Durable local learning state and evidence, distinct from lesson rendering."""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone

import lesson
from runner import run_code, cancel_active_runs

VERSION = '3.8.0-portfolio'
HEADER = 'order_id,item,quantity,status\n'
MAX_TEXT = 200_000
MAX_FILES = 8


class AppError(Exception):
    def __init__(self, code, message, status=400, details=None):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + secrets.token_hex(5) + '.tmp')
    try:
        with temporary.open('w', encoding='utf-8', newline='') as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_exact(path):
    with Path(path).open('r',encoding='utf-8',newline='') as file:
        return file.read(MAX_TEXT+1)


def fingerprint(task):
    material = {k: task[k] for k in ('code', 'files', 'selected_file', 'minimum_qty')}
    return hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def validate_csv(text):
    """The provided file checker; this is not work claimed as the learner's."""
    if not isinstance(text, str) or not text or text.startswith('\ufeff'):
        raise AppError('input_invalid', '文件需要UTF-8无BOM文本，并包含四列标题；空文件不是只有表头的文件。')
    try:
        reader = csv.reader(io.StringIO(text, newline=''), strict=True)
        header = next(reader)
        if len(header) != 4 or set(header) != {'order_id','item','quantity','status'}:
            raise AppError('input_invalid', '首行必须恰好包含 order_id、item、quantity、status 四个不重复列名。', details={'line':1})
        rows, seen = [], set()
        for number, values in enumerate(reader, 2):
            if len(values) != 4:
                raise AppError('input_invalid', f'第{number}行需要4列，目前有{len(values)}列。', details={'line':number})
            row = dict(zip(header, values))
            if not row['order_id'] or row['order_id'] in seen:
                raise AppError('input_invalid', f'第{number}行的order_id为空或重复。', details={'line':number,'column':'order_id'})
            seen.add(row['order_id'])
            digits=row['quantity'].lstrip('0')
            if not re.fullmatch(r'[0-9]+', row['quantity']) or len(digits)>3 or not digits or not 1 <= int(digits) <= 999:
                raise AppError('input_invalid', f"第{number}行quantity需要1–999整数，目前为{row['quantity']!r}。请修正文件后重试。", details={'line':number,'column':'quantity'})
            if row['status'] not in {'confirmed','cancelled','pending'}:
                raise AppError('input_invalid', f"第{number}行status需要confirmed、cancelled或pending，目前为{row['status']!r}。", details={'line':number,'column':'status'})
            rows.append(row)
        return rows
    except (csv.Error, StopIteration) as exc:
        raise AppError('input_invalid', 'CSV格式无法读取，请检查引号和列数：' + str(exc)) from exc


def expected_result(text, kind, minimum):
    rows = validate_csv(text)
    selected = [r for r in rows if r['status']=='confirmed' and (kind=='practice' or int(r['quantity'])>=minimum)]
    return {'order_count':len(selected),'unit_count':sum(int(r['quantity']) for r in selected)}


def result_matches(actual, expected):
    return (isinstance(actual, dict) and set(actual)==set(expected)
            and all(type(actual[k]) is int and actual[k]==v for k,v in expected.items()))


def _csv(rows, reordered=False):
    stream = io.StringIO(newline='')
    columns = ['status','item','order_id','quantity'] if reordered else ['order_id','item','quantity','status']
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    for order_id,item,quantity,status in rows:
        writer.writerow(dict(order_id=order_id,item=item,quantity=quantity,status=status))
    return stream.getvalue()


def hidden_cases(kind, minimum):
    # These fixtures are independent of the lesson's visible values and vary by attempt.
    salt = secrets.token_hex(3)
    n = 10 + secrets.randbelow(30)
    rows = [(salt+'a','纸,笔',n,'confirmed'),(salt+'b','中文',3,'pending'),(salt+'c','杯',2,'confirmed'),(salt+'d','盒',19,'cancelled')]
    cases = [('只有表头', HEADER, minimum), ('没有已确认订单',_csv([('x','物品',12,'pending'),('y','盒',8,'cancelled')]),minimum),
             ('单个已确认订单',_csv([('one','刀,叉套装',12,'confirmed')]),minimum),
             ('新数据与两位数数量',_csv(rows),minimum),('列顺序改变',_csv(rows,True),minimum),
             ('订单顺序改变',_csv(rows[::-1]),minimum),
             ('增加独立订单',_csv(rows+[(salt+'new','新订单',n,'confirmed')]),minimum),
             ('修改取消订单数量',_csv([(*r[:2],777,r[3]) if r[3]=='cancelled' else r for r in rows]),minimum),
             ('修改已确认数量',_csv([(*r[:2],r[2]+5,r[3]) if r[3]=='confirmed' else r for r in rows]),minimum)]
    if kind=='challenge':
        boundary = [('below','少一件',4,'confirmed'),('equal','刚好',5,'confirmed'),('above','多一件',6,'confirmed'),('cancel','取消大单',20,'cancelled')]
        cases += [('至少包含等于',_csv(boundary),5),('状态与门槛同时成立',_csv(boundary),1),('没有订单达到门槛',_csv(boundary),999)]
    return cases


class LearningEngine:
    def __init__(self, data_dir, timeout=3.0):
        self.root = Path(data_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_path = self.root/'state.json'
        self.lock = threading.RLock()
        self.running = set()
        self.closed = threading.Event()
        self.timeout = timeout
        if self.state_path.exists():
            try:
                self.state = json.loads(self.state_path.read_text(encoding='utf-8'))
                if self.state.get('schema_version') != 1:
                    raise ValueError('不支持的状态版本')
            except (OSError, ValueError) as exc:
                raise RuntimeError(f'无法读取已有学习记录；为保护草稿没有覆盖文件：{self.state_path}。{exc}') from exc
            # Rebase paths after a directory move without discarding authored content.
            for task in self.state['tasks'].values():
                self._paths(task)
            self._sync_external()
        else:
            practice = self._make_task('practice','practice', '自己统计已确认订单', lesson.PRACTICE_CODE,
                                       {'orders_demo.csv':lesson.DEMO_CSV,'header_only.csv':HEADER},3)
            challenge = self._challenge(1)
            self.state = {'schema_version':1,'revision':0,'stage':'welcome','diagnostic':{'answers':{},'completed':False},
                          'active_task':'practice','tasks':{'practice':practice,'challenge-1':challenge},'attempts':[], 'created_at':now()}
            self._persist(self.state)

    def _paths(self, task):
        base = self.root/'workspace'/'P-CSV-01'/task['id']
        task['paths'] = {name:str(base/'data'/name) for name in task['files']}
        task['code_path'] = str(base/('practice.py' if task['kind']=='practice' else 'challenge.py'))

    def _ensure_files(self, task):
        for name,text in task['files'].items():
            path = Path(task['paths'][name])
            if not path.exists(): atomic_write(path,text)
        path=Path(task['code_path'])
        if not path.exists(): atomic_write(path,task['code'])

    def _make_task(self, task_id, kind, name, code, files, minimum):
        task={'id':task_id,'kind':kind,'name':name,'code':code,'files':files,'selected_file':next(iter(files)),
              'minimum_qty':minimum,'prediction':{'order_count':'','unit_count':'','selected_order_ids':[]},'help_level':0,'answer_viewed':False,
              'reference_viewed':False,'feedback_help':False,'last_result':None,'status':'not_started','revision':0,
              'created_at':now(),'saved_at':now()}
        self._paths(task)
        self._ensure_files(task)
        return task

    def _challenge(self,index):
        variant=lesson.make_challenge(index)
        return self._make_task(f'challenge-{index}','challenge',variant['name'],lesson.CHALLENGE_CODE,
                               {'orders_independent.csv':variant['csv'],'header_only.csv':HEADER},variant['minimum_qty'])

    def _persist(self,state):
        atomic_write(self.state_path,json.dumps(state,ensure_ascii=False,indent=2))
        self.state=state

    def _sync_external(self):
        """External edits in the shown folder are drafts, never silently overwritten."""
        new=copy.deepcopy(self.state); changed=False
        for task in new['tasks'].values():
            material_changed=False
            for name,path in task['paths'].items():
                try:
                    disk=read_exact(path)
                except (OSError,UnicodeError):
                    continue
                if len(disk)<=MAX_TEXT and disk!=task['files'][name]:
                    task['files'][name]=disk;material_changed=True
            try: disk=read_exact(task['code_path'])
            except (OSError,UnicodeError): disk=task['code']
            if len(disk)<=MAX_TEXT and disk!=task['code']:
                task['code']=disk;material_changed=True
            if material_changed:
                task['revision']+=1;task['status']='needs_recheck' if task['last_result'] else 'draft'
                if task['last_result']:task['last_result']['stale']=True
                task['saved_at']=now();changed=True
            error=self._disk_error(task)
            if task.get('file_error')!=error:
                task['file_error']=error
                task['status']='needs_recheck' if task['last_result'] else 'draft'
                if task['last_result']:task['last_result']['stale']=True
                changed=True
        if changed:
            new['revision']+=1
            self._persist(new)

    def get_state(self):
        with self.lock:
            self._sync_external()
            return copy.deepcopy(self.state)

    def _disk_error(self,task):
        for path in (task['code_path'],task['paths'][task['selected_file']]):
            try:
                text=read_exact(path)
                if len(text)>MAX_TEXT:
                    return {'type':'FileTooLarge','message':f'磁盘文件超过本课200000字符限制：{path}','path':path}
            except (OSError,UnicodeError) as exc:
                return {'type':type(exc).__name__,'message':f'磁盘文件无法读取：{path}。请恢复该文件或明确保存你的草稿后再运行。','path':path}
        return None

    def bootstrap(self):
        return {'state':self.get_state(),'lesson':lesson.LESSON,'version':VERSION,
                'environment':{'python':sys.version.split()[0],'workspace':str(self.root/'workspace'),'platform':platform.system()}}

    def close(self):
        self.closed.set()
        cancel_active_runs(self.closed)

    def _task(self,task_id,state=None):
        task=(state or self.state)['tasks'].get(task_id)
        if task is None: raise AppError('task_not_found','找不到这个练习实例。',404)
        return task

    def save(self,payload):
        with self.lock:
            self._sync_external()
            if type(payload.get('expected_revision')) is not int or payload['expected_revision']!=self.state['revision']:
                raise AppError('conflict','另一处内容已经更新。请保留当前编辑内容，比较后恢复，不能直接覆盖。',409,{'state':copy.deepcopy(self.state)})
            new=copy.deepcopy(self.state)
            if 'stage' in payload:
                if payload['stage'] not in {'welcome','diagnostic','concepts','example','demo','practice','challenge','history','review'}:
                    raise AppError('invalid_stage','学习步骤不存在。')
                new['stage']=payload['stage']
            if 'diagnostic' in payload:
                diagnostic=payload['diagnostic']
                if not isinstance(diagnostic,dict) or not isinstance(diagnostic.get('answers',{}),dict):
                    raise AppError('invalid_diagnostic','起点检查记录格式不正确。')
                new['diagnostic']=copy.deepcopy(diagnostic)
                # Completion here records the UI diagnostic only, never final task mastery.
                new['diagnostic']['completed']=bool(diagnostic.get('completed',False))
            if 'active_task' in payload:
                self._task(payload['active_task'],new);new['active_task']=payload['active_task']
            patch=payload.get('task')
            rollback=[]
            if patch is not None:
                if not isinstance(patch,dict): raise AppError('invalid_task','草稿格式不正确。')
                task=self._task(patch.get('id'),new);before=fingerprint(task)
                # A save must not silently replace unreadable external edits with the old cache.
                for disk_path in [task['code_path'],*task['paths'].values()]:
                    try:
                        disk_text=read_exact(disk_path)
                        if len(disk_text)>MAX_TEXT:raise UnicodeError('文件超过本课大小上限')
                    except FileNotFoundError:
                        continue  # Explicitly saving a task can restore its missing saved draft.
                    except (OSError,UnicodeError) as exc:
                        raise AppError('external_file_conflict',f'磁盘文件有无法读取的外部修改，未覆盖：{disk_path}。请先修复编码或文件大小。',409) from exc
                if 'code' in patch:
                    if not isinstance(patch['code'],str) or len(patch['code'])>MAX_TEXT: raise AppError('invalid_code','代码需要文本，且不能超过200000字符。')
                    task['code']=patch['code']
                if 'files' in patch:
                    if not isinstance(patch['files'],dict) or set(patch['files'])-set(task['files']):
                        raise AppError('invalid_file','只能保存本练习提供的文件。')
                    for name,text in patch['files'].items():
                        if not isinstance(text,str) or len(text)>MAX_TEXT: raise AppError('invalid_file','文件需要文本，且不能超过200000字符。')
                        task['files'][name]=text
                if 'selected_file' in patch:
                    if patch['selected_file'] not in task['files']:raise AppError('invalid_file','请选择本练习的文件。')
                    task['selected_file']=patch['selected_file']
                if 'minimum_qty' in patch:
                    value=patch['minimum_qty']
                    if type(value) is not int or not 1<=value<=999:raise AppError('invalid_parameter','门槛需要1–999整数。')
                    task['minimum_qty']=value
                if 'prediction' in patch:
                    if not isinstance(patch['prediction'],dict):raise AppError('invalid_prediction','预测格式不正确。')
                    prediction=patch['prediction']
                    selected=prediction.get('selected_order_ids',task['prediction'].get('selected_order_ids',[]))
                    if not isinstance(selected,list) or len(selected)>1000 or any(not isinstance(v,str) or len(v)>100 for v in selected):
                        raise AppError('invalid_prediction','勾选的订单编号需要文本列表，每项不超过100字符，最多1000项。')
                    task['prediction']={k:str(prediction.get(k,''))[:20] for k in ('order_count','unit_count')}
                    task['prediction']['selected_order_ids']=list(dict.fromkeys(selected))
                if before!=fingerprint(task):
                    task['revision']+=1
                    task['status']='needs_recheck' if task['last_result'] else 'draft'
                    if task['last_result']:task['last_result']['stale']=True
                task['saved_at']=now()
                for path,text in [(Path(task['code_path']),task['code'])]+[(Path(task['paths'][n]),s) for n,s in task['files'].items()]:
                    old=path.read_bytes() if path.exists() else None
                    rollback.append((path,old))
            new['revision']+=1
            try:
                if patch is not None:
                    for path,text in [(Path(task['code_path']),task['code'])]+[(Path(task['paths'][n]),s) for n,s in task['files'].items()]:atomic_write(path,text)
                    task['file_error']=self._disk_error(task)
                self._persist(new)
            except OSError as exc:
                for path,old in rollback:
                    if old is not None:
                        try:atomic_write(path,old.decode('utf-8'))
                        except OSError:pass
                raise AppError('save_failed','保存失败；请保留编辑内容后重试。'+str(exc),500) from exc
            return {'state':copy.deepcopy(new)}

    def help(self,task_id,level):
        with self.lock:
            new=copy.deepcopy(self.state);task=self._task(task_id,new)
            if type(level) is int and level in (1,2,3):
                task['help_level']=max(task['help_level'],level);content=lesson.HINTS[task['kind']][level-1]
            elif level=='answer':
                task['answer_viewed']=True;content=lesson.ANSWERS[task['kind']]
            elif level=='reference':
                task['reference_viewed']=True;content=lesson.DEMO_CODE
            else:raise AppError('invalid_help','提示层级不存在。')
            task.setdefault('help_events',[]).append({'level':level,'at':now()})
            new['revision']+=1;self._persist(new)
            return {'content':content,'state':copy.deepcopy(new)}

    def new_task(self):
        with self.lock:
            new=copy.deepcopy(self.state)
            index=1+max([int(k.split('-')[-1]) for k in new['tasks'] if k.startswith('challenge-')],default=0)
            task=self._challenge(index);new['tasks'][task['id']]=task;new['active_task']=task['id'];new['stage']='challenge'
            new['revision']+=1;self._persist(new)
            return {'task_id':task['id'],'state':copy.deepcopy(new)}

    @staticmethod
    def _help_record(task):
        return {'level':task['help_level'],'answer':task['answer_viewed'],'reference':task['reference_viewed'],'feedback':task['feedback_help']}

    def _feedback(self,attempt,kind):
        error=attempt.get('error') or {};typ=error.get('type');actual=attempt.get('actual')
        if typ=='FileNotFoundError':return '程序找不到文件。请检查是否使用传入的csv_path，并比较实际尝试的路径。'
        if typ=='KeyError':return '程序取的列名与CSV首行可能不一致。比较报错键和文件首行，注意大小写。'
        if typ=='TypeError':
            message=error.get('message','')
            if 'NoneType' in message:return '有变量仍是None。检查练习中的待填写初值；两个累计变量应能接收整数相加。'
            if 'str' in message and 'int' in message:return "quantity从CSV读出来还是文本，例如'2'。检查是否先用int转换，再参与加法或数量比较。"
            return '代码使用了不兼容的类型或函数参数。查看下方原始错误和代码行，比较函数签名及参与运算的值。'
        if typ in {'SyntaxError','IndentationError','TabError'}:return 'Python在所示行附近无法读懂代码。检查冒号、括号、引号和缩进；可展开完整错误。'
        if actual is None and not error:return '代码没有返回约定结果。打印只显示文字；请检查return，并把它放在遍历完成之后。'
        if isinstance(actual,dict) and isinstance(attempt.get('expected'),dict):
            expected=attempt['expected']
            if set(actual)!={'order_count','unit_count'}:
                return '返回字典需要order_count和unit_count这两个键，分别表示订单数和件数。先核对返回结构，再检查累计逻辑。'
            if actual.get('order_count') is None or actual.get('unit_count') is None:
                return '累计结果仍是None，说明待填写的初始值还没有完成。两个累计变量从0开始记账，再补上已确认订单的筛选和两次累加。'
            if kind=='practice' and actual.get('order_count')==5 and actual.get('unit_count') in (15,17):
                return '取消和待确认订单可能也算进去了。先查看A02是否进入了累计。'
            if actual.get('order_count')==1 and expected['order_count']>1:
                return '前面的累计可能被覆盖或提前结束。检查两个0是否在循环外、return是否在遍历结束之后。'
        if kind=='challenge':return '先逐行核对两个条件：已经确认，并且数量至少达到门槛；等于门槛也必须包含。'
        return '对照实际与预期的订单数、件数，逐行确认哪些订单应该累计；代码结果必须随文件内容变化。'

    def run(self,task_id,mode='run'):
        if self.closed.is_set():raise AppError('server_closing','程序正在关闭，请重新启动后继续。',503)
        if mode not in {'run','submit'}:raise AppError('invalid_mode','运行方式不正确。')
        with self.lock:
            self._sync_external()
            if task_id in self.running:raise AppError('already_running','这个练习正在运行，请等待本次结果。',409)
            task=copy.deepcopy(self._task(task_id));task['_source_error']=self._disk_error(task);self.running.add(task_id)
        try:
            attempt=self._execute(task,mode)
            with self.lock:
                # Editors outside the browser do not acquire this lock. Re-read
                # their draft before deciding whether this frozen run is current.
                self._sync_external()
                new=copy.deepcopy(self.state);current=self._task(task_id,new)
                # Assistance requested while running also belongs to this task instance.
                attempt['help']=self._help_record(current)
                if attempt.get('feedback'):
                    current['feedback_help']=True;attempt['help']['feedback']=True
                source_error=self._disk_error(current)
                attempt['stale']=fingerprint(current)!=attempt['fingerprint'] or source_error!=task.get('_source_error')
                if source_error and attempt['stale']:attempt['current_source_error']=source_error
                attempt['finished_at']=now()
                if not attempt['stale']:
                    current['last_result']=attempt
                    if mode=='submit':current['status']={'passed':'passed','failed':'failed','incomplete':'incomplete','input_invalid':'input_invalid'}[attempt['status']]
                    elif current['status']!='passed':current['status']='ran'
                else:
                    current['status']='needs_recheck'
                    if current['last_result']:current['last_result']['stale']=True
                new['attempts'].append({k:attempt[k] for k in ('id','task_id','mode','task_revision','started_at','duration_ms','status','summary','help','stale')})
                atomic_write(self.root/'attempts'/(attempt['id']+'.json'),json.dumps(attempt,ensure_ascii=False,indent=2))
                new['revision']+=1;self._persist(new)
                return {'attempt':copy.deepcopy(attempt),'state':copy.deepcopy(new)}
        finally:
            with self.lock:self.running.discard(task_id)

    def _execute(self,task,mode):
        started=time.monotonic();filename=task['selected_file'];text=task['files'][filename]
        attempt={'id':secrets.token_hex(12),'task_id':task['id'],'mode':mode,'task_revision':task['revision'],
                 'fingerprint':fingerprint(task),'started_at':now(),'duration_ms':0,'status':'incomplete','summary':'',
                 'actual':None,'expected':None,'stdout':'','error':None,'checks':[],'help':self._help_record(task),
                 'snapshot':{'code':task['code'],'filename':filename,'csv':text,'minimum_qty':task['minimum_qty'],'prediction':task['prediction']},
                 'source_path':task['paths'][filename], 'rule_version':'P-CSV-01-v1','python_version':sys.version.split()[0],
                 'course_id':'python','application_version':VERSION}
        if task.get('_source_error'):
            attempt.update(status='input_invalid',summary=task['_source_error']['message'],error=task['_source_error'],source_unavailable=True)
            attempt['duration_ms']=round((time.monotonic()-started)*1000)
            return attempt
        try:
            expected=expected_result(text,task['kind'],task['minimum_qty'])
        except AppError as exc:
            attempt.update(status='input_invalid',summary=exc.message,error={'type':'CSVInputError','message':exc.message,**(exc.details or {})})
            attempt['duration_ms']=round((time.monotonic()-started)*1000);return attempt
        result=run_code(task['code'],text,task['kind'],task['minimum_qty'],filename=filename,timeout=self.timeout,cancel_event=self.closed)
        attempt.update(actual=result.get('actual'),expected=expected,stdout=result.get('stdout',''),error=result.get('error'))
        attempt['execution_path']=result.get('execution_path');attempt['input_unchanged']=result.get('input_unchanged',True)
        unfinished_types={'ExecutionTerminated','ExecutionTimeout','ExecutionCancelled','RunnerReportError','RunnerError','OutputLimitExceeded'}
        if result.get('timed_out') or result.get('environment_failure') or (result.get('error') or {}).get('type') in unfinished_types:
            attempt['status']='incomplete';attempt['summary']='运行环境失败，验证未完成。请查看错误后重试。'
            if result.get('timed_out'):
                attempt['summary']='本次执行超出时间预算，运行器健康检查正常；请检查循环是否能结束后重试。' if result.get('runner_healthy') else '执行超时，原因待判；运行器健康检查未通过，验证未完成。请保留草稿后重试。'
            if not result.get('timed_out') and not result.get('environment_failure'):
                attempt['summary']='子进程未完成有效报告，验证未完成。请查看执行错误与已产生输出后重试。'
            attempt['timeout_evidence']={k:result.get(k) for k in ('timed_out','runner_healthy','time_budget_seconds','exit_code')}
        else:
            passed=not result.get('error') and result_matches(result.get('actual'),expected) and result.get('input_unchanged',True)
            attempt['checks'].append({'label':'当前选择的真实文件','passed':passed})
            attempt['status']='passed' if passed else 'failed'
            if not result.get('input_unchanged',True):attempt['summary']='程序修改了输入文件；本课要求读取并统计，不修改来源文件。'
            if mode=='submit' and passed:
                # The selected public file is frozen above; hidden files use the same code snapshot.
                for label,csv_text,minimum in hidden_cases(task['kind'],task['minimum_qty']):
                    probe=run_code(task['code'],csv_text,task['kind'],minimum,filename='case_'+secrets.token_hex(4)+'.csv',timeout=self.timeout,cancel_event=self.closed)
                    if probe.get('timed_out') or probe.get('environment_failure') or (probe.get('error') or {}).get('type') in unfinished_types:
                        attempt['status']='incomplete';attempt['summary']='检查未完成：'+label+'执行超时或未返回有效报告。请修正后重试。';attempt['checks'].append({'label':label,'passed':False,'incomplete':True});attempt['timeout_evidence']={k:probe.get(k) for k in ('timed_out','runner_healthy','time_budget_seconds','exit_code')};break
                    ok=not probe.get('error') and probe.get('input_unchanged',True) and result_matches(probe.get('actual'),expected_result(csv_text,task['kind'],minimum))
                    attempt['checks'].append({'label':label,'passed':ok})
                    if not ok:attempt['status']='failed'
                # No hidden inputs, stdout, error values or expected results leave this method.
            if not attempt['summary']:
                if attempt['status']=='passed':attempt['summary']='本次提交的全部检查通过。' if mode=='submit' else '当前文件运行结果符合预期；运行不等于提交通过。'
                elif attempt['status']=='failed':attempt['summary']='这次结果还不符合要求。请查看差异和失败的检查类别。'
            if attempt['status']=='failed':attempt['feedback']=self._feedback(attempt,task['kind'])
        attempt['duration_ms']=round((time.monotonic()-started)*1000)
        return attempt

    def demo(self):
        task={'id':'demo','kind':'practice','code':lesson.DEMO_CODE,'files':{'orders_demo.csv':lesson.DEMO_CSV},
              'selected_file':'orders_demo.csv','minimum_qty':3,'prediction':{},'revision':0,'help_level':0,
              'answer_viewed':False,'reference_viewed':False,'feedback_help':False,'paths':{'orders_demo.csv':'示范独立临时文件'}}
        attempt=self._execute(task,'run');attempt['mode']='demo';attempt['summary']='完整示范已真实运行。这个结果不计入你的练习通过记录。' if attempt['status']=='passed' else attempt['summary']
        return {'attempt':attempt}

    def get_attempt(self,attempt_id):
        if not isinstance(attempt_id,str) or not re.fullmatch(r'[a-f0-9]{24}',attempt_id):raise AppError('attempt_not_found','找不到这次记录。',404)
        path=self.root/'attempts'/(attempt_id+'.json')
        try:return {'attempt':json.loads(path.read_text(encoding='utf-8'))}
        except OSError as exc:raise AppError('attempt_not_found','找不到这次记录。',404) from exc

    def download(self,task_id,name):
        with self.lock:
            self._sync_external();task=self._task(task_id)
            if name in task['files']:path=Path(task['paths'][name])
            elif name in {'code','practice.py','challenge.py'}:path=Path(task['code_path'])
            else:raise AppError('invalid_file','该文件不属于此练习。',404)
            return path.name,path.read_bytes()

    def export(self):
        with self.lock:
            state=self.get_state()
            attempts=[self.get_attempt(a['id'])['attempt'] for a in state['attempts']]
            return {'version':VERSION,'exported_at':now(),'state':state,'attempts':attempts}

    def open_folder(self,task_id):
        with self.lock:path=Path(self._task(task_id)['code_path']).parent
        if os.environ.get('CAREERGYM_PREVIEW')=='1':return {'opened':False,'message':'远程预览不能打开你电脑的文件夹；本地运行后可使用此按钮。','path':str(path)}
        if sys.platform=='win32':
            os.startfile(str(path))
            return {'opened':True,'message':'已打开本课文件夹。','path':str(path)}
        return {'opened':False,'message':'此系统请复制路径，在文件管理器中打开。','path':str(path)}
