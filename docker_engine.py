"""Durable Docker lab orchestration; every operational record comes from tools.

The workbench supplies fixed, inspectable commands. A missing Docker daemon is
an environment block, never an offline substitute for container evidence.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
import threading
import time

from engine import AppError, atomic_write, now
from docker_runner import DockerTransport, redact

VERSION = '3.8.0-portfolio'
LAB_VERSION = 'docker-d01-v1'
LAB_SOURCE = Path(__file__).resolve().parent/'docker_lab'
MAX_TEXT = 100_000
ACTIONS = {'check_environment','start','observe','validate_config','apply','restart_api',
           'check_ready','write_note','recreate_api','check_api_persistence','down','up',
           'check_stack_persistence','stop_db','check_outage','start_db','check_recovery',
           'pause','resume','refresh','verify'}
MUTATIONS = {'start','apply','restart_api','write_note','recreate_api','down','up','stop_db',
             'start_db','pause','resume'}


def sha(value):
    if not isinstance(value, bytes):
        value = str(value).encode('utf-8')
    return hashlib.sha256(value).hexdigest()


def config_hash(compose, port):
    return sha(json.dumps({'compose':compose,'port':port}, ensure_ascii=False, sort_keys=True))


def clean_json(value):
    return json.loads(json.dumps(value, ensure_ascii=False))


class LabStop(Exception):
    def __init__(self, message, status='incomplete'):
        self.message, self.status = message, status


class DockerEngine:
    def __init__(self, data_root, transport=None, lab_source=None):
        self.root = Path(data_root).resolve()/'docker'
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_path = self.root/'state.json'
        self.attempt_dir = self.root/'attempts'
        self.attempt_dir.mkdir(exist_ok=True)
        self.job_dir = self.root/'jobs'
        self.job_dir.mkdir(exist_ok=True)
        self.lab_source = Path(lab_source or LAB_SOURCE)
        self.transport = transport or DockerTransport()
        self.lock = threading.RLock()
        self.closed = threading.Event()
        self.jobs = {}
        self.active_job = None
        self.thread = None
        self.environment_cache = None
        if self.state_path.exists():
            try:
                self.state = json.loads(self.state_path.read_text(encoding='utf-8'))
                if self.state['schema_version'] != 1:
                    raise ValueError('不支持的Docker状态版本')
            except (ValueError, KeyError, OSError) as exc:
                raise RuntimeError(f'Docker学习记录无法读取，未覆盖原文件：{self.state_path}。{exc}') from exc
            for project in self.state['projects'].values():
                project['environment'] = {'status':'unknown','summary':'重新打开后需检查真实服务状态；历史记录仍保留。','checked_at':None}
            self._sync_external()
        else:
            self.state = {'schema_version':1,'revision':0,'active_project':None,'stage':'welcome',
                          'diagnostic':{},'projects':{},'history':[],'created_at':now()}
            self._persist()
        self._restore_jobs()

    def _persist_job(self,job):
        atomic_write(self.job_dir/(job['id']+'.json'),json.dumps(self._public_job(job),ensure_ascii=False,indent=2))

    def _restore_jobs(self):
        completed={row.get('job_id'):row for row in self.state['history'] if row.get('job_id')}
        for path in self.job_dir.glob('job-*.json'):
            try:
                job=json.loads(path.read_text(encoding='utf-8'))
                if job['id']!=path.stem or not re.fullmatch(r'job-[a-f0-9]{20}',job['id']):
                    raise ValueError('作业身份不一致')
                if job.get('status') in ('queued','running'):
                    evidence=completed.get(job['id'])
                    if evidence:
                        job.update(status='completed',attempt_id=evidence['id'],finished_at=evidence['finished_at'])
                    else:
                        job.update(status='failed',interrupted=True,outcome_unknown=True,finished_at=now(),
                                   error='服务中断，本次动作是否已在Docker完成尚未确认。未自动重试；请先检查当前环境和已有证据。')
                    self._persist_job(job)
                self.jobs[job['id']]=job
            except (OSError,ValueError,KeyError) as exc:
                raise RuntimeError(f'Docker作业记录无法恢复，未覆盖原记录：{path}。{exc}') from exc

    def _persist(self):
        self.state['saved_at'] = now()
        atomic_write(self.state_path, json.dumps(self.state,ensure_ascii=False,indent=2))

    def _bump(self):
        self.state['revision'] += 1
        self._persist()

    def _project(self, project_id):
        if not isinstance(project_id,str) or project_id not in self.state['projects']:
            raise AppError('project_not_found','没有找到这个Docker实验，请先准备实验。',404)
        return self.state['projects'][project_id]

    def _check_revision(self, payload):
        if type(payload.get('expected_revision')) is not int or payload['expected_revision'] != self.state['revision']:
            raise AppError('conflict','另一页已更新Docker记录，本页修改没有覆盖它。请比较后选择保留。',409,
                           {'state':self.get_state()})

    def _idle(self):
        if self.closed.is_set():
            raise AppError('server_closing','程序正在关闭。',503)
        if self.active_job:
            raise AppError('job_busy','真实命令仍在执行，当前草稿请保留，完成后再保存或切换。',409,
                           {'job':self._public_job(self.jobs[self.active_job])})

    def _public_project(self,p):
        public=copy.deepcopy({k:v for k,v in p.items() if not k.startswith('_')})
        public['ownership']={'status':'owned' if self._owned(p) else 'unavailable',
                             'summary':'' if self._owned(p) else self._ownership_message()}
        return public

    def _owned(self,p):
        return p.get('_owner_data_root')==str(self.root.parent)

    @staticmethod
    def _ownership_message():
        return '此实验没有绑定当前学习目录，或来自其他目录的副本。只保留历史，未访问原实验文件；请准备一个新实验。'

    def _assert_owned(self,p):
        if not self._owned(p):raise LabStop(self._ownership_message(),'manual_review')

    def _require_owned(self,p):
        if not self._owned(p):raise AppError('project_ownership',self._ownership_message(),409)

    def get_state(self):
        with self.lock:
            state=copy.deepcopy(self.state)
            state['projects']={k:self._public_project(p) for k,p in self.state['projects'].items()}
            state['running_job']=self._public_job(self.jobs[self.active_job]) if self.active_job else None
            state['interrupted_jobs']=[self._public_job(job) for job in self.jobs.values() if job.get('outcome_unknown')]
            return state

    def _lesson(self):
        import docker_lesson
        return copy.deepcopy(docker_lesson.LESSON)

    def bootstrap(self):
        with self.lock:
            if not self.active_job:
                self._sync_external()
            if self.environment_cache is None:
                self.environment_cache=self.transport.environment()
                self.environment_cache['checked_at']=now()
            environment=copy.deepcopy(self.environment_cache)
            environment.update(platform=sys.platform, real_execution=bool(self.transport.real_docker))
            return {'state':self.get_state(),'lesson':self._lesson(),'environment':environment,'version':VERSION}

    def _read_env(self,p):
        self._assert_owned(p)
        root=Path(p['path'])
        if root.is_symlink() or root.resolve()!=root:
            raise LabStop('实验目录路径发生变化，已停止访问，请核对原目录。','manual_review')
        path=root/'.env'
        if path.is_symlink():
            raise LabStop('实验.env变成了链接，已停止执行，请核对实验目录。','manual_review')
        values={}
        try:
            lines=path.read_text(encoding='utf-8-sig').splitlines()
        except OSError as exc:
            raise LabStop('无法读取实验.env，保留现有记录，未重建凭据。') from exc
        for line in lines:
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            if '=' not in line:
                raise LabStop('.env有无法识别的行，请恢复实验提供的格式。','manual_review')
            key,value=line.split('=',1)
            key,value=key.strip(),value.strip()
            if key in values:
                raise LabStop('.env同一字段重复，不能确定实际配置。','manual_review')
            values[key]=value
        if set(values)!={'COMPOSE_PROJECT_NAME','APP_PORT','LAB_DB_PASSWORD'}:
            raise LabStop('.env发生预期范围外修改；只允许改变APP_PORT，请人工核对。','manual_review')
        if values['COMPOSE_PROJECT_NAME']!=p['project_name'] or sha(values['LAB_DB_PASSWORD'])!=p['_password_hash']:
            raise LabStop('实验项目名或凭据发生变化。没有连接其他项目或重新生成密码，请恢复原值。','manual_review')
        if not values['APP_PORT'].isdigit() or not 1024<=int(values['APP_PORT'])<=65535:
            raise LabStop('APP_PORT需为1024–65535内整数。','failed')
        return values

    def _sync_external(self):
        changed=False
        for p in self.state['projects'].values():
            try:
                self._assert_owned(p)
                path=Path(p['path'])/'compose.yaml'
                if path.is_symlink():
                    raise LabStop('配置文件变成链接，需要人工核对。')
                compose=path.read_text(encoding='utf-8-sig')
                if len(compose)>MAX_TEXT:
                    raise LabStop('配置文件超出长度限制。')
                env=self._read_env(p)
                port=int(env['APP_PORT'])
                fingerprint=config_hash(compose,port)
                if fingerprint!=p['config_hash']:
                    p.update(compose=compose,port=port,config_hash=fingerprint,
                             config_revision=p['config_revision']+1,
                             validation={'status':'stale','summary':'文件在程序外修改过，需要重新检查。','attempt_id':None})
                    p['_proof']={k:v for k,v in p.get('_proof',{}).items() if k=='initial'}
                    changed=True
                p['file_error']=None
            except (OSError,UnicodeError,LabStop) as exc:
                error=str(exc) if not isinstance(exc,LabStop) else exc.message
                if p.get('file_error')!=error:
                    p['file_error']=error
                    p['environment']={'status':'blocked','summary':error,'checked_at':now()}
                    if not self._owned(p):
                        p['validation']={'status':'manual_review','summary':error,'attempt_id':p.get('last_attempt')}
                    changed=True
        if changed:
            self._bump()

    def _prepare(self,payload,variant):
        self._check_revision(payload)
        self._idle()
        template=self.lab_source/'compose.template.yaml'
        if not template.is_file():
            raise AppError('lab_unavailable','实验包模板尚未就绪，未创建不完整实验。',503)
        service,wrong,default_port=('store','db',18081) if variant=='new_condition' else ('db','localhost',18080)
        port=payload.get('port',default_port)
        if type(port) is not int or not 1024<=port<=65535:
            raise AppError('invalid_port','端口需为1024–65535内整数。')
        supplied=payload.get('path')
        if supplied is not None and (not isinstance(supplied,str) or not supplied.strip() or len(supplied)>2000):
            raise AppError('invalid_path','实验目录需要有效路径。')
        if supplied and os.name!='nt' and re.match(r'^[A-Za-z]:',supplied):
            raise AppError('invalid_path','当前程序在Linux运行，请使用本机Linux目录；Windows路径应在你的Windows程序中选择。')
        pid='lab-'+secrets.token_hex(5)
        path=Path(supplied).expanduser().resolve() if supplied else (self.root/'labs'/pid).resolve()
        if path==Path(path.anchor) or path.is_symlink():
            raise AppError('invalid_path','请使用独立的新实验目录。')
        for existing in self.state['projects'].values():
            if Path(existing['path'])==path:
                try:self._validate_manifest(existing)
                except LabStop as exc:raise AppError('manifest_changed',exc.message,409)
                self.state['active_project']=existing['id'];self._bump()
                return {'state':self.get_state(),'project':self._public_project(existing),'restored':True}
        if path.exists() and (not path.is_dir() or any(path.iterdir())):
            raise AppError('directory_not_empty','这个目录已有内容，未覆盖。请选择一个新的空目录。')
        path.mkdir(parents=True,exist_ok=True)
        project_name='cg-d01-'+secrets.token_hex(4)
        password=secrets.token_hex(24)
        compose=template.read_text(encoding='utf-8').replace('__DB_SERVICE__',service).replace('__INITIAL_DB_HOST__',wrong)
        files={}
        # Copy only provider-owned package files; no user paths are imported.
        for name in ('api','db','tools','images.lock.json','README.md'):
            source=self.lab_source/name
            if not source.exists():
                raise AppError('lab_incomplete',f'实验包缺少{name}，没有生成可运行项目。',503)
        for source in self.lab_source.rglob('*'):
            rel=source.relative_to(self.lab_source)
            if any(part in {'__pycache__','.git','evidence','.lab'} for part in rel.parts) or source.suffix=='.pyc':
                continue
            if not source.is_file() or rel.as_posix()=='compose.template.yaml':
                continue
            if source.is_symlink():
                raise AppError('lab_invalid','实验包包含符号链接，停止准备。')
            target=path/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
            files[rel.as_posix()]=sha(target.read_bytes())
        atomic_write(path/'compose.yaml',compose)
        env=f'COMPOSE_PROJECT_NAME={project_name}\nAPP_PORT={port}\nLAB_DB_PASSWORD={password}\n'
        atomic_write(path/'.env',env)
        try:(path/'.env').chmod(0o600)
        except OSError:pass
        (path/'.lab').mkdir(exist_ok=True)
        (path/'evidence').mkdir(exist_ok=True)
        manifest={'schema_version':1,'id':pid,'lab_version':LAB_VERSION,'project_name':project_name,
                  'service':service,'db_service':service,'port':port,'files':files,
                  'allowed_changes':['compose.yaml:services.api.environment.DB_HOST','.env:APP_PORT']}
        atomic_write(path/'lab-manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        project={'id':pid,'title':'新条件：从配置找出数据库服务' if variant=='new_condition' else 'D01：API活着，数据库为什么不通',
                 'path':str(path),'variant':variant,'service':service,'port':port,'project_name':project_name,
                 'compose':compose,'config_hash':config_hash(compose,port),'config_revision':0,'applied_hash':None,
                 'help_level':0,'answer_viewed':False,'prediction':'','explanation':'','selected_evidence':[],
                 'stage':'check_environment','validation':{'status':'incomplete','summary':'尚未取得真实Docker实作证据。','attempt_id':None},
                 'environment':{'status':'unknown','summary':'实验文件已准备，尚未启动服务。','checked_at':None},
                 'last_attempt':None,'attempt_note':None,'created_at':now(),'file_error':None,
                 '_files':files,'_password_hash':sha(password),'_template':compose,'_proof':{},'_started':False,
                 '_owner_data_root':str(self.root.parent)}
        self.state['projects'][pid]=project
        self.state['active_project']=pid
        self.state['stage']='check_environment'
        self._bump()
        return {'state':self.get_state(),'project':self._public_project(project)}

    def prepare(self,payload):
        with self.lock:return self._prepare(payload,'main')

    def new_task(self,payload):
        with self.lock:return self._prepare(payload,'new_condition')

    def save(self,payload):
        with self.lock:
            self._check_revision(payload);self._idle();self._sync_external();self._check_revision(payload)
            original=copy.deepcopy(self.state)
            state=copy.deepcopy(self.state)
            if 'active_project' in payload:
                if payload['active_project'] is not None or state['projects']:
                    self._project(payload['active_project'])
                state['active_project']=payload['active_project']
            if 'stage' in payload:
                state['stage']=self._text(payload['stage'],100)
            if 'diagnostic' in payload:
                if not isinstance(payload['diagnostic'],dict) or len(json.dumps(payload['diagnostic']))>20000:
                    raise AppError('invalid_diagnostic','诊断记录过大或格式错误。')
                state['diagnostic']=clean_json(payload['diagnostic'])
            target=payload.get('project')
            rollback=[]
            if target is not None:
                if not isinstance(target,dict):raise AppError('invalid_project','项目修改需为对象。')
                p=state['projects'][self._project(target.get('id'))['id']]
                self._require_owned(p)
                old_annotations={k:copy.deepcopy(p[k]) for k in ('prediction','explanation','selected_evidence')}
                for name in ('prediction','explanation','stage'):
                    if name in target:p[name]=self._text(target[name],20000 if name!='stage' else 100)
                if 'selected_evidence' in target:
                    ids=target['selected_evidence']
                    if not isinstance(ids,list) or len(ids)>20 or any(not isinstance(x,str) for x in ids):
                        raise AppError('invalid_evidence','请选择已有的真实证据记录。')
                    known=self._evidence_ids(p['id'])
                    if any(x not in known for x in ids):
                        raise AppError('invalid_evidence','证据不存在或属于另一项目，未保存。')
                    p['selected_evidence']=list(dict.fromkeys(ids))
                if any(p[k]!=v for k,v in old_annotations.items()) and p['validation']['status']=='passed':
                    p['validation']={'status':'stale','summary':'预测、解释或证据选择改过，请重新核对本轮提交；实际操作历史仍保留。','attempt_id':None}
                if 'compose' in target:p['compose']=self._text(target['compose'],MAX_TEXT)
                if 'port' in target:
                    if type(target['port']) is not int or not 1024<=target['port']<=65535:
                        raise AppError('invalid_port','端口需为1024–65535内整数。')
                    p['port']=target['port']
                fingerprint=config_hash(p['compose'],p['port'])
                if fingerprint!=p['config_hash']:
                    env=self._read_env(self._project(p['id']))
                    p.update(config_hash=fingerprint,config_revision=p['config_revision']+1,
                             validation={'status':'stale','summary':'文件已保存，容器尚未更新；相关证据需要重查。','attempt_id':None})
                    p['_proof']={k:v for k,v in p['_proof'].items() if k=='initial'}
                    compose_path=Path(p['path'])/'compose.yaml';env_path=Path(p['path'])/'.env'
                    for path in (compose_path,env_path):
                        if path.is_symlink():raise AppError('unsafe_path','配置路径变成链接，未覆盖。')
                        rollback.append((path,path.read_text(encoding='utf-8')))
                    env_text=f"COMPOSE_PROJECT_NAME={p['project_name']}\nAPP_PORT={p['port']}\nLAB_DB_PASSWORD={env['LAB_DB_PASSWORD']}\n"
                    try:
                        atomic_write(compose_path,p['compose']);atomic_write(env_path,env_text)
                    except OSError:
                        for path,text in rollback:atomic_write(path,text)
                        raise
            try:
                self.state=state;self._bump()
            except OSError:
                self.state=original
                for path,text in rollback:atomic_write(path,text)
                raise AppError('save_failed','保存失败，原稿仍保留，请保留页面修改后重试。',500)
            return {'state':self.get_state()}

    @staticmethod
    def _text(value,limit):
        if not isinstance(value,str) or len(value)>limit or '\x00' in value:
            raise AppError('invalid_text',f'内容需要文本且不超过{limit}字符。')
        return value

    def help(self,payload):
        with self.lock:
            project=self._project(payload.get('project_id'))
            level=payload.get('level')
            if type(level) is not int or level not in (1,2,3):raise AppError('invalid_help','提示级别需为1、2或3。')
            import docker_lesson
            hints=docker_lesson.HINTS
            hint=copy.deepcopy(hints[level-1] if isinstance(hints,list) else hints[level])
            replacements={'{db_service}':project['service'],'{service}':project['service'],
                          '{port}':str(project['port']),'{path}':project['path'],
                          '{base_uri}':f"http://127.0.0.1:{project['port']}"}
            for key,value in list(hint.items()):
                if isinstance(value,str):
                    for old,new in replacements.items():value=value.replace(old,new)
                    hint[key]=value
            project['help_level']=max(project['help_level'],level)
            project['answer_viewed'] |= level==3
            self._bump()
            return {'state':self.get_state(),'help':hint}

    def _evidence_ids(self,pid):
        out={}
        for item in self.state['history']:
            if item['project_id']==pid:
                try:
                    attempt=self._read_attempt(item['id'])
                    for record in attempt['records']:out[record['id']]=(attempt,record)
                except (OSError,ValueError):pass
        return out

    def _read_attempt(self,aid):
        if not isinstance(aid,str) or not re.fullmatch(r'docker-[a-f0-9]{20}',aid):
            raise AppError('attempt_not_found','没有找到这次Docker记录。',404)
        path=self.attempt_dir/(aid+'.json')
        if not path.is_file():raise AppError('attempt_not_found','没有找到这次Docker记录。',404)
        return json.loads(path.read_text(encoding='utf-8'))

    def get_attempt(self,aid):
        with self.lock:return {'attempt':self._read_attempt(aid)}

    def export(self):
        with self.lock:
            return {'version':VERSION,'state':self.get_state(),
                    'attempts':[self._read_attempt(x['id']) for x in self.state['history']],
                    'notice':'脱敏学习证据，不含数据库凭据；此文件不是可导入的运行环境备份。'}

    @staticmethod
    def _public_job(job):
        return {k:copy.deepcopy(v) for k,v in job.items() if not k.startswith('_')}

    def action(self,payload):
        with self.lock:
            self._check_revision(payload);self._idle();self._sync_external();self._check_revision(payload)
            action=payload.get('action')
            if action not in ACTIONS:raise AppError('invalid_action','不支持这个实验动作。')
            pid=payload.get('project_id')
            project=copy.deepcopy(self._project(pid)) if pid else None
            if project is None and action!='check_environment':raise AppError('project_required','请先准备实验。')
            if project:self._require_owned(project)
            jid='job-'+secrets.token_hex(10)
            actor='developer_validation' if payload.get('actor')=='developer_validation' else ('automatic_refresh' if action=='refresh' and payload.get('actor')=='automatic_refresh' else 'explicit_user_action')
            job={'id':jid,'status':'queued','action':action,'project_id':pid,'started_at':now(),'finished_at':None,'actor':actor,'state_revision':self.state['revision']}
            try:self._persist_job(job)
            except OSError as exc:raise AppError('save_failed','作业记录未能保存，没有启动Docker动作。',500) from exc
            self.jobs[jid]=job;self.active_job=jid
            self.thread=threading.Thread(target=self._execute_job,args=(job,project),daemon=True)
            self.thread.start()
            return {'job':self._public_job(job)}

    def get_job(self,jid):
        with self.lock:
            if jid not in self.jobs:raise AppError('job_not_found','作业不存在；如果服务重启，请查看历史和重新检查环境。',404)
            job=self.jobs[jid]
            result={'job':self._public_job(job)}
            if job['status'] in ('completed','failed'):
                result['state']=self.get_state()
                if job.get('attempt_id'):result['attempt']=self._read_attempt(job['attempt_id'])
            return result

    def _execute_job(self,job,p):
        aid='docker-'+secrets.token_hex(10)
        attempt={'id':aid,'job_id':job['id'],'project_id':job['project_id'],'action':job['action'],'status':'incomplete',
                 'summary':'尚未完成。','checks':[],'records':[],'started_at':now(),'finished_at':None,
                 'config_hash':p['config_hash'] if p else None,'config_revision':p['config_revision'] if p else None,
                 'help_level':p['help_level'] if p else 0,'answer_viewed':p['answer_viewed'] if p else False,
                 'real_execution':bool(self.transport.real_docker),'initiator':job.get('actor','explicit_user_action'),
                 'course_id':'docker','rule_version':LAB_VERSION,'application_version':VERSION,'stale':False,
                 'state_revision':job.get('state_revision'),
                 'prediction':p.get('prediction','') if p else '', 'explanation':p.get('explanation','') if p else '',
                 'selected_evidence':p.get('selected_evidence',[]) if p else [],
                 'snapshot':{key:copy.deepcopy(p[key]) for key in ('id','project_name','service','compose','port','config_hash','config_revision')} if p else None}
        env_password=''
        try:
            with self.lock:
                job['status']='running'
                self._persist_job(job)
            if p:env_password=self._read_env(p)['LAB_DB_PASSWORD']
            self._run_action(job['action'],p,attempt)
        except LabStop as exc:
            attempt.update(status=exc.status,summary=exc.message)
        except Exception as exc:
            attempt.update(status='incomplete',summary='程序未能完成本次检查，已保留真实输出和原稿。')
            attempt['internal_error']=f'{type(exc).__name__}: {exc}'
        if not self.transport.real_docker and attempt['status']=='passed':
            attempt.update(status='incomplete',summary='此为替身传输的程序逻辑检查，不是真实Docker实作证据。')
        attempt['finished_at']=now()
        attempt=redact(attempt,[env_password])
        if attempt['snapshot']:attempt['snapshot']['redacted']=True
        for i,record in enumerate(attempt['records']):
            record['id']=f'{aid}:r{i:03d}'
            record.setdefault('title',record.get('command') or record.get('url') or record.get('kind','观察'))
            record.setdefault('observed_at',attempt['started_at'])
        with self.lock:
            commit_state=None
            state_committed=False
            try:
                if p:
                    # External editors can change files even while UI saves are
                    # paused. Such a job remains history, not current evidence.
                    self._sync_external()
                    current=self._project(p['id'])
                    attempt['help_level']=max(attempt['help_level'],current['help_level'])
                    attempt['answer_viewed']=attempt['answer_viewed'] or current['answer_viewed']
                    try:self._execution_files(p)
                    except (LabStop,OSError,UnicodeError) as exc:
                        attempt['stale']=True
                        attempt['stale_reason']=exc.message if isinstance(exc,LabStop) else '实验文件已无法读取。'
                        attempt['execution_status']=attempt['status']
                        attempt.update(status='manual_review' if attempt['status']=='manual_review' else 'incomplete',
                                       summary='实验文件已改变或无法读取；本次输出保留为历史，不能确认当前草稿。')
                commit_state=copy.deepcopy(self.state)
                if p:
                    attempt['portable_copy']={'status':'skipped','summary':'实验文件变化，未写入该实验目录。'}
                    if not attempt['stale']:
                        try:
                            self._assert_owned(p)
                            self._validate_manifest(p)
                            evidence_dir=Path(p['path'])/'evidence'
                            if evidence_dir.is_symlink() or evidence_dir.resolve()!=evidence_dir:
                                raise OSError('证据目录路径已改变。')
                            attempt['portable_copy']={'status':'saved','summary':'实验目录中已保存脱敏副本。'}
                            atomic_write(evidence_dir/(aid+'.json'),json.dumps(attempt,ensure_ascii=False,indent=2))
                        except (OSError,LabStop,UnicodeError):
                            attempt['portable_copy']={'status':'failed','summary':'实验目录副本未保存；完整记录保存在当前学习目录历史中。'}
                atomic_write(self.attempt_dir/(aid+'.json'),json.dumps(attempt,ensure_ascii=False,indent=2))
                job['attempt_id']=aid
                if p:
                    current=self._project(p['id'])
                    keys=('_started','attempt_note') if attempt['stale'] else ('_proof','_started','attempt_note','applied_hash','environment')
                    for key in keys:
                        if key in p:current[key]=p[key]
                    current['last_attempt']=aid
                    if attempt['stale']:
                        current['_proof']={key:value for key,value in current.get('_proof',{}).items() if key=='initial'}
                        current['validation']={'status':'manual_review' if attempt['status']=='manual_review' else 'stale',
                                               'summary':attempt['summary'],'attempt_id':aid}
                        current['environment']={'status':'unknown','summary':'实验文件已变化，请重新核对实际服务。','checked_at':None}
                    elif job['action']=='verify':
                        current['validation']={'status':attempt['status'],'summary':attempt['summary'],'attempt_id':aid}
                    elif attempt['status'] in ('failed','manual_review'):
                        current['validation']={'status':attempt['status'],'summary':attempt['summary'],'attempt_id':aid}
                summary={k:attempt[k] for k in ('id','project_id','action','status','summary','started_at','finished_at',
                                               'config_hash','config_revision','help_level','answer_viewed','stale','job_id')}
                self.state['history'].append(summary)
                self._bump()
                state_committed=True
                job.update(status='completed',attempt_id=aid,finished_at=now())
                self._persist_job(job)
            except OSError as exc:
                if commit_state is not None and not state_committed:self.state=commit_state
                job.update(status='failed',finished_at=now(),error=('作业终态标记保存失败，实际证据已保留在历史中。' if state_committed else '证据保存失败，未确认通过。请保留当前内容。'))
                try:self._persist_job(job)
                except OSError:pass
            finally:self.active_job=None

    def close(self):
        self.closed.set();self.transport.close()
        if self.thread and self.thread.is_alive():self.thread.join(timeout=8)
        # An unfinished worker keeps its durable queued/running marker. A future
        # process reports unknown outcome; it never replays a possibly done write.
        return not (self.thread and self.thread.is_alive())

    # Operational helpers below only accept the prepared project and fixed argv.
    def _validate_manifest(self,p):
        self._assert_owned(p)
        root=Path(p['path']);path=root/'lab-manifest.json'
        if root.resolve()!=root or root.is_symlink() or path.is_symlink():
            raise LabStop('实验路径或清单变成链接，已暂停恢复。','manual_review')
        try:manifest=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):raise LabStop('实验清单缺失或无法读取，未覆盖原目录。','manual_review')
        expected={'schema_version':1,'id':p['id'],'lab_version':LAB_VERSION,'project_name':p['project_name'],
                  'service':p['service'],'db_service':p['service'],'files':p['_files']}
        if any(manifest.get(k)!=v for k,v in expected.items()):
            raise LabStop('实验清单身份与学习记录不一致，未复用或覆盖该目录。','manual_review')

    def _record(self,a,r,role=None,title=None):
        record=copy.deepcopy(r)
        if role:record['role']=role
        if title:record['title']=title
        a['records'].append(record)
        return r

    def _cmd(self,p,a,args,timeout=20,role=None,required=False):
        if p:self._assert_owned(p)
        r=self.transport.command(args,cwd=p['path'] if p else None,timeout=timeout)
        self._record(a,r,role)
        if required and (r.get('exit_code')!=0 or r.get('timeout') or r.get('truncated')):
            message=(r.get('stderr','')+' '+r.get('stdout','')).lower()
            if any(x in message for x in ('port is already allocated','address already in use','ports are not available')):
                raise LabStop('API宿主机端口已被占用。没有停止未知进程；请在本实验端口框选择其他端口，再用up应用配置。')
            if any(x in message for x in ('pull access denied','failed to solve','failed to resolve','network is unreachable','proxyconnect','lookup registry','tls handshake timeout')):
                raise LabStop('镜像或依赖下载失败，保留了实际registry/DNS/proxy输出。请先修复网络或镜像准备；不要改DB_HOST掩盖下载问题。')
            if 'yaml' in message and any(x in message for x in ('line','unmarshal','mapping','parse')):
                raise LabStop('Compose配置无法解析。请查看原始错误中的行号和缩进，修正草稿后先重试配置检查。','failed')
            raise LabStop('命令未完成，请查看本次原始输出。超时、网络或引擎问题不计作学习错误。')
        return r

    def _compose(self,p,a,args,timeout=30,required=False,role=None):
        # Validate again for each command: a later compose invocation must not
        # consume a file changed after the action's initial config validation.
        self._execution_files(p)
        return self._cmd(p,a,['compose','--project-directory',p['path'],'--env-file',str(Path(p['path'])/'.env'),
                            '-p',p['project_name'],'-f',str(Path(p['path'])/'compose.yaml')]+args,
                         timeout=timeout,required=required,role=role)

    def _http(self,p,a,path,method='GET',payload=None,role=None):
        self._assert_owned(p)
        return self._record(a,self.transport.http(p['port'],path,method=method,payload=payload),role)

    def _wait(self,p,a,path='/health/ready',expected=200):
        self._assert_owned(p)
        passed,records=self.transport.wait_http(p['port'],path,expected=expected,timeout=60,max_attempts=30)
        for r in records:self._record(a,r,'wait_http')
        if not passed:
            last=records[-1] if records else {}
            error=(last.get('body') or {}).get('error',{}) if isinstance(last.get('body'),dict) else {}
            category=error.get('category');host=error.get('db_host')
            explanations={'dns_error':f'API当前目标{host}无法解析，请对照配置中的数据库服务名。',
                          'connection_refused':f'API连接目标{host}被拒绝，请核对它指向哪个容器，以及数据库是否已启动。',
                          'connection_timeout':'连接数据库超时，请核对本实验服务状态和网络。',
                          'authentication_failed':'数据库认证失败，请恢复实验提供的原凭据，不要尝试用户已有数据库。',
                          'schema_missing':'数据库可访问，但notes表尚不可用，请检查数据库初始化与健康日志。',
                          'dependency_missing':'API提供的数据库驱动不可用，这是实验包环境问题。'}
            hint=explanations.get(category,'请查看最后真实HTTP状态、正文或连接错误，保留本轮记录后诊断。')
            raise LabStop('有限等待未收到要求的HTTP状态，后续验证已停止。'+hint)
        return records[-1]

    def _check(self,a,name,passed,detail):
        a['checks'].append({'name':name,'passed':bool(passed),'detail':detail})
        return bool(passed)

    def _require_checks(self,a,summary='这次实际检查符合当前步骤要求。'):
        if a['checks'] and all(c['passed'] for c in a['checks']):
            a.update(status='passed',summary=summary)
            return True
        a.update(status='failed',summary='实际证据尚未符合本步要求，请查看逐项差异。')
        return False

    def _execution_files(self,p):
        """Read-only check against the job snapshot; never issue Docker commands."""
        self._validate_manifest(p)
        root=Path(p['path'])
        if root.is_symlink() or root.resolve()!=root:raise LabStop('实验目录变成链接，需要人工核对。','manual_review')
        for rel,digest in p['_files'].items():
            path=root/rel
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file() or sha(path.read_bytes())!=digest:
                raise LabStop(f'提供的实验文件{rel}已改变，不能沿用原验收。请人工核对，不会执行未知实验配置。','manual_review')
        env=self._read_env(p)
        compose_path=root/'compose.yaml'
        if compose_path.is_symlink():raise LabStop('Compose配置变成链接，需要人工核对。','manual_review')
        compose=compose_path.read_text(encoding='utf-8-sig')
        if config_hash(compose,int(env['APP_PORT']))!=p['config_hash']:
            raise LabStop('实验配置与本次执行快照不一致，不能继续使用本轮证据。请刷新并重新检查。')
        return compose,env

    def _guard_files(self,p,a):
        compose,env=self._execution_files(p)
        root=Path(p['path'])
        pattern=re.compile(r'^(\s*DB_HOST:\s*)([^\r\n]*)(\r?)$',re.M)
        matches=list(pattern.finditer(compose))
        base_matches=list(pattern.finditer(p['_template']))
        if len(matches)!=1 or len(base_matches)!=1:
            raise LabStop('DB_HOST字段缺失、重复或缩进格式改变。请先核对YAML；其他设计可单列人工审查。','manual_review')
        host=matches[0].group(2).strip().strip('"\'')
        canonical=pattern.sub(lambda m:m.group(1)+'__HOST__'+m.group(3),compose)
        baseline=pattern.sub(lambda m:m.group(1)+'__HOST__'+m.group(3),p['_template'])
        if canonical!=baseline or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,62}',host):
            raise LabStop('修改超出本实验的DB_HOST/APP_PORT范围，已保留草稿并暂停执行。其他可行方案需要人工核对，不据此认定思路错误。','manual_review')
        config=self._compose(p,a,['config','--format','json'],required=True,role='resolved_config')
        try:
            parsed=json.loads(config['stdout'])
            if set(parsed.get('services',{}))!={'api',p['service']}:
                raise ValueError('服务身份不一致')
            api=parsed['services']['api'];db=parsed['services'][p['service']]
            ae=api['environment'];de=db['environment']
            if ae['DB_HOST']!=host:
                raise ValueError('实际解析的DB_HOST不同')
            if str(ae['DB_PORT'])!='5432':
                raise ValueError('数据库端口不同')
            if ae.get('DB_USER')!='learner' or ae.get('DB_NAME')!='lab' or de.get('POSTGRES_USER')!='learner' or de.get('POSTGRES_DB')!='lab':
                raise ValueError('数据库身份不同')
            if ae.get('DB_PASSWORD')!=env['LAB_DB_PASSWORD'] or de.get('POSTGRES_PASSWORD')!=env['LAB_DB_PASSWORD']:
                raise ValueError('提供凭据与实际配置不一致')
            ports=api.get('ports',[])
            if len(ports)!=1 or ports[0].get('host_ip')!='127.0.0.1' or str(ports[0].get('published'))!=str(p['port']) or str(ports[0].get('target'))!='8000' or ports[0].get('protocol','tcp')!='tcp' or db.get('ports'):
                raise ValueError('端口映射不同')
            if api.get('privileged') or db.get('privileged') or api.get('container_name') or db.get('container_name') or api.get('volumes'):
                raise ValueError('容器权限或挂载改变')
            mounts=db.get('volumes',[])
            if len(mounts)!=2 or not any(m.get('type')=='volume' and m.get('source')=='pgdata' and m.get('target')=='/var/lib/postgresql/data' for m in mounts):
                raise ValueError('数据卷合同不同')
            bind=[m for m in mounts if m.get('type')=='bind']
            if len(bind)!=1 or Path(bind[0].get('source','')).resolve()!=(root/'db/init.sql').resolve() or not bind[0].get('read_only') or bind[0].get('target')!='/docker-entrypoint-initdb.d/001-notes.sql':
                raise ValueError('初始化文件挂载不同')
            if not re.fullmatch(r'postgres:17[.][0-9]+-alpine@sha256:[a-f0-9]{64}',db.get('image','')):
                raise ValueError('数据库镜像未锁定')
        except (ValueError,KeyError,TypeError) as exc:
            raise LabStop('Compose解析结果与实验合同不一致，未执行服务修改。','manual_review') from exc
        # Config record must not retain passwords, including the complete raw JSON.
        safe=redact(parsed,[env['LAB_DB_PASSWORD']])
        a['records'][-1]['stdout']=json.dumps(safe,ensure_ascii=False,indent=2)
        return host

    def _snapshot(self,p,a,allow_unapplied_port=False):
        ids=self._cmd(p,a,['ps','-a','--filter',f"label=com.docker.compose.project={p['project_name']}",
                          '--format','{{.ID}}'],required=True,role='project_containers')
        result={'containers':{},'volume':None,'valid':True}
        for cid in ids['stdout'].split():
            if not re.fullmatch(r'[a-f0-9]{12,64}',cid):
                raise LabStop('Docker返回了无法识别的容器身份，停止核对。')
            inspect=self.transport.command(['inspect',cid],cwd=p['path'],timeout=10)
            if inspect.get('exit_code')!=0:raise LabStop('无法读取实验容器当前身份。')
            try:data=json.loads(inspect['stdout'])[0]
            except (ValueError,KeyError,IndexError,TypeError):raise LabStop('容器检查输出无法解析。')
            labels=data.get('Config',{}).get('Labels') or {}
            service=labels.get('com.docker.compose.service')
            if labels.get('com.docker.compose.project')!=p['project_name'] or labels.get('io.careergym.lab')!=p['project_name'] or service not in ('api',p['service']):
                raise LabStop('发现项目名冲突或未归属本实验的容器；未对它执行修改。','manual_review')
            if service in result['containers']:
                raise LabStop('同一服务出现多个容器，不能确定HTTP与数据库证据归属。','manual_review')
            networks=data.get('NetworkSettings',{}).get('Networks') or {}
            if set(networks)!={p['project_name']+'_default'}:
                raise LabStop('容器网络不再是本实验独立默认网络，暂停验收。','manual_review')
            ports=data.get('HostConfig',{}).get('PortBindings') or {}
            if service=='api':
                binding=ports.get('8000/tcp')
                if set(ports)!={'8000/tcp'} or not isinstance(binding,list) or len(binding)!=1 or binding[0].get('HostIp')!='127.0.0.1' or (not allow_unapplied_port and str(binding[0].get('HostPort'))!=str(p['port'])):
                    raise LabStop('API当前宿主机端口与本实验不一致，不能向该地址采集通过证据。','manual_review')
            elif ports:
                raise LabStop('数据库暴露了非预期宿主机端口，暂停验收。','manual_review')
            env={x.split('=',1)[0]:x.split('=',1)[1] for x in data.get('Config',{}).get('Env',[]) if '=' in x}
            safe={'id':data['Id'],'service':service,'image':data.get('Image'),'status':data.get('State',{}).get('Status'),
                  'health':data.get('State',{}).get('Health',{}).get('Status'),'db_host':env.get('DB_HOST'),
                  'db_port':env.get('DB_PORT'),'project':p['project_name'],'networks':list(networks),'ports':ports,
                  'mounts':[{'type':m.get('Type'),'name':m.get('Name'),'destination':m.get('Destination')} for m in data.get('Mounts',[])]}
            result['containers'][service]=safe
            self._record(a,{'kind':'container','command':f'docker inspect {cid}（仅保留脱敏字段）','data':safe},'container_identity')
            if service==p['service']:
                mounts=[m for m in safe['mounts'] if m['destination']=='/var/lib/postgresql/data']
                if len(mounts)!=1 or mounts[0]['type']!='volume' or mounts[0]['name']!=p['project_name']+'_pgdata':
                    raise LabStop('数据库不是本项目预期命名卷，未将它当成持久化证据。','manual_review')
                volume=self.transport.command(['volume','inspect',mounts[0]['name']],cwd=p['path'],timeout=10)
                if volume.get('exit_code')!=0:raise LabStop('无法读取实验卷身份。')
                try:v=json.loads(volume['stdout'])[0]
                except (ValueError,KeyError,IndexError):raise LabStop('卷检查输出无法解析。')
                vl=v.get('Labels') or {}
                if vl.get('com.docker.compose.project')!=p['project_name'] or vl.get('io.careergym.lab')!=p['project_name']:
                    raise LabStop('卷标签不属于本实验，停止持久化验证。','manual_review')
                if not v.get('CreatedAt'):
                    raise LabStop('Docker未返回卷创建身份，不能据此确认是原数据卷。')
                result['volume']={'name':v['Name'],'created_at':v.get('CreatedAt'),'driver':v.get('Driver'),'labels':vl}
                self._record(a,{'kind':'volume','command':'docker volume inspect '+v['Name'],'data':result['volume']},'volume_identity')
        return result

    def _sql(self,p,a,note=None):
        query='SELECT 1;' if note is None else "SELECT row_to_json(n)::text FROM (SELECT id,text FROM notes WHERE id='"+note['NoteId']+"') n;"
        return self._compose(p,a,['exec','-T',p['service'],'psql','-X','-v','ON_ERROR_STOP=1','-U','learner','-d','lab','-t','-A','-c',query],role='direct_sql')

    @staticmethod
    def _note_matches(record,note):
        body=record.get('body') or {}
        return record.get('http_status')==200 and body.get('id')==note['NoteId'] and body.get('text')==note['NoteText']

    def _sql_matches(self,record,note):
        try:data=json.loads(record.get('stdout','').strip())
        except ValueError:return False
        return record.get('exit_code')==0 and data=={'id':note['NoteId'],'text':note['NoteText']}

    def _note(self,p,create=False):
        self._assert_owned(p)
        path=Path(p['path'])/'.lab'/'attempt.json'
        if path.is_symlink():raise LabStop('本轮记录文件变成链接，停止核对。','manual_review')
        if path.exists():
            try:note=json.loads(path.read_text(encoding='utf-8-sig'))
            except (ValueError,OSError):raise LabStop('原持久化记录无法读取，未生成新ID冒充恢复。')
            if not re.fullmatch(r'[a-z0-9-]{8,100}',note.get('NoteId','')) or not isinstance(note.get('NoteText'),str) or not 1<=len(note['NoteText'])<=1000:
                raise LabStop('本轮记录ID或内容无效，未继续执行。','manual_review')
            if p.get('attempt_note') and p['attempt_note']!=note:
                raise LabStop('本轮ID或内容被替换，不能把新记录作为旧记录的保留证据。','manual_review')
            p['attempt_note']=note
            return note
        marker=path.parent/'attempt-started.json'
        if marker.exists() or p.get('attempt_note') or not create:
            raise LabStop('本轮持久化记录缺失；请核对原文件，不能用新ID冒充连续验证。')
        note={'NoteId':'note-'+secrets.token_hex(12),'NoteText':'careergym-'+secrets.token_hex(24),
              'AttemptId':'persist-'+secrets.token_hex(12),'CreatedAt':now()}
        atomic_write(marker,json.dumps({'AttemptId':note['AttemptId'],'CreatedAt':note['CreatedAt']}))
        atomic_write(path,json.dumps(note,ensure_ascii=False,indent=2));p['attempt_note']=note
        return note

    def _proof(self,p,key,a,data=None):
        if not self.transport.real_docker:return
        p['_proof'][key]={'attempt_id':a['id'],'at':now(),'config_hash':p['config_hash'],
                          'note_id':(p.get('attempt_note') or {}).get('NoteId'),**(data or {})}

    @staticmethod
    def _invalidate(p,keys):
        for key in keys:p['_proof'].pop(key,None)

    def _first_start_conflicts(self,p,a):
        # A stopped/deleted container can leave an orphaned named volume or
        # network. An unused project must never attach to those silently.
        for kind,name in [('volume',p['project_name']+'_pgdata'),('network',p['project_name']+'_default')]:
            r=self._cmd(p,a,[kind,'inspect',name],role='initial_collision_check')
            if r.get('exit_code')==0:
                raise LabStop(f'首次启动前已存在同名{kind}，没有复用它。请核对来源或准备新实验目录。','manual_review')
            combined=(r.get('stderr','')+' '+r.get('stdout','')).lower()
            if r.get('timeout') or not any(t in combined for t in ('no such','not found','does not exist')):
                raise LabStop('无法确定项目资源是否冲突，未启动服务；请查看Docker原始错误。')

    def _run_action(self,action,p,a):
        environment=self.transport.environment()
        environment['checked_at']=now()
        with self.lock:self.environment_cache=copy.deepcopy(environment)
        for r in environment.get('records',[]):self._record(a,r,'environment')
        if p:p['environment']={k:environment.get(k) for k in ('status','summary','checked_at')}
        if action=='check_environment':
            a.update(status='observed' if environment['status']=='ready' else 'incomplete',summary=environment['summary'])
            return
        # Config parsing can still run with a CLI/Compose and no daemon.
        if action=='validate_config' and environment.get('compose'):
            host=self._guard_files(p,a)
            a.update(status='observed',summary=f'Compose真实解析通过，DB_HOST当前为{host}。这不证明服务已经启动。')
            return
        if environment['status']!='ready':raise LabStop(environment['summary'])
        host=self._guard_files(p,a)
        before=self._snapshot(p,a,allow_unapplied_port=action in {'start','apply','restart_api','down','up','pause','resume'})
        containers=before['containers']
        if action=='start' and not p['_started'] and containers:
            raise LabStop('首次启动前已存在同项目容器，已停止以避免覆盖。请核对项目来源。','manual_review')
        if action=='start' and not p['_started']:
            self._first_start_conflicts(p,a)
        commands={'start':['up','-d','--build'],'apply':['up','-d','--no-deps','api'],
                  'restart_api':['restart','api'],'recreate_api':['up','-d','--no-deps','--force-recreate','api'],
                  'down':['down'],'up':['up','-d'],'stop_db':['stop',p['service']],
                  'start_db':['start',p['service']],'pause':['stop'],'resume':['start']}
        if action in commands:
            if action in {'recreate_api','down'}:
                note=self._note(p)
                if 'written' not in p['_proof']:raise LabStop('请先完成本轮真实写入及直接SQL核对，再验证重建保留。','failed')
                live=self._http(p,a,'/health/live',role='live')
                base={'containers':before['containers'],'volume':before['volume'],
                      'instance_id':(live.get('body') or {}).get('instance_id')}
            downstream=['recreated','api_persistence','down','up','stack_persistence','stopped','outage','restarted_db','recovery','verified']
            if action in {'start','apply','restart_api'}:
                self._invalidate(p,['ready','written']+downstream)
            elif action=='recreate_api':self._invalidate(p,downstream)
            elif action=='down':self._invalidate(p,['down','up','stack_persistence','stopped','outage','restarted_db','recovery','verified'])
            elif action=='stop_db':self._invalidate(p,['stopped','outage','restarted_db','recovery','verified'])
            elif action=='start_db':self._invalidate(p,['restarted_db','recovery','verified'])
            self._compose(p,a,commands[action],timeout=300 if action=='start' else 90,required=True,role='lifecycle')
            if action in {'start','up','apply'}:p['_started']=True
            if action=='apply':p['applied_hash']=p['config_hash'];self._proof(p,'applied',a)
            if action=='recreate_api':self._proof(p,'recreated',a,base)
            if action=='down':self._proof(p,'down',a,base)
            if action=='up':self._proof(p,'up',a)
            if action=='stop_db':self._proof(p,'stopped',a)
            if action=='start_db':self._proof(p,'restarted_db',a)
            if action=='pause':p['environment']={'status':'paused','summary':'本实验容器已暂停；历史证据保留，卷未清除。','checked_at':now()}
            else:p['environment']={'status':'needs_check','summary':'命令已返回，需用HTTP与实际容器状态核对效果。','checked_at':now()}
            a.update(status='observed',summary='命令已实际执行。请继续本步对应的观察，不把命令返回当成全部验证通过。')
            if action=='restart_api':a['summary']='restart已执行；它不会加载新环境配置。请检查实际DB_HOST与ready，必要时使用up应用文件。'
            return
        if action=='observe':
            live=self._wait(p,a,'/health/live',200)
            ready=self._http(p,a,'/health/ready',role='ready_failure')
            logs=self._compose(p,a,['logs','--no-color','--tail','60','api'],role='api_logs')
            sql=self._sql(p,a)
            self._compose(p,a,['ps','--all'],role='service_status')
            self._check(a,'API存活',live.get('http_status')==200,'真实live响应为200。')
            self._check(a,'数据库访问失败',ready.get('http_status')==503,'初始故障要求ready=503。')
            self._check(a,'直接SQL可用',sql.get('exit_code')==0 and sql.get('stdout','').strip()=='1','在数据库容器直接执行SELECT 1。')
            self._check(a,'实际错误目标',(ready.get('body') or {}).get('error',{}).get('db_host')==host and host!=p['service'],'HTTP错误的目标与当前错误DB_HOST相符。')
            self._check(a,'日志包含失败目标',logs.get('exit_code')==0 and host in logs.get('stdout','') and 'db_error' in logs.get('stdout',''),'保留实际日志类别和目标。')
            if self._require_checks(a,'已观察到API存活、数据库直接可用，但API连接目标错误。请从实际记录选择两条证据并解释。'):
                self._proof(p,'initial',a,{'host':host,'config_hash':p['config_hash']})
            return
        if action in {'check_ready','refresh'}:
            runtime=containers.get('api',{}).get('db_host')
            ready=self._wait(p,a) if action=='check_ready' and runtime==host==p['service'] else self._http(p,a,'/health/ready',role='current_ready')
            live=self._http(p,a,'/health/live',role='current_live')
            if action=='refresh':
                p['environment']={'status':'ready' if ready.get('http_status')==200 else 'needs_diagnosis',
                                  'summary':f"当前live={live.get('http_status')}，ready={ready.get('http_status')}，容器DB_HOST={runtime}。历史通过不代表当前状态。",'checked_at':now()}
                a.update(status='observed',summary=p['environment']['summary'])
                return
            self._check(a,'实际环境已更新',runtime==host==p['service'],f'文件DB_HOST={host}；容器DB_HOST={runtime}；服务名={p["service"]}。')
            self._check(a,'真实ready',ready.get('http_status')==200 and (ready.get('body') or {}).get('db_host')==p['service'],'ready真正查询数据库且返回当前目标。')
            self._check(a,'双服务归属',set(containers)=={'api',p['service']},'两个容器均属于本项目。')
            if self._require_checks(a):
                p['applied_hash']=p['config_hash'];p['environment']={'status':'ready','summary':'当前API实际连接本实验数据库成功。','checked_at':now()}
                self._proof(p,'ready',a)
            elif runtime!=host:
                a['summary']=f'文件的DB_HOST已是{host}，容器仍是{runtime}：文件尚未应用。restart不会加载新环境变量，请检查后用up更新API。'
            elif host!=p['service']:
                a['summary']=f'容器已使用文件中的目标{host}，但它不是当前配置中的数据库服务名。请从服务列表与错误响应重新定位。'
            return
        if action=='write_note':
            self._wait(p,a)
            if 'ready' not in p['_proof'] or p['_proof']['ready']['config_hash']!=p['config_hash']:
                raise LabStop('先检查当前实际环境和ready，再开始持久化写入。','failed')
            note=self._note(p,create=True)
            # Even an idempotent replay is a new write observation. Do not let
            # re-inserting a deleted record revive old persistence evidence.
            self._invalidate(p,['written','recreated','api_persistence','down','up','stack_persistence','stopped','outage','restarted_db','recovery','verified'])
            post=self._http(p,a,'/api/notes',method='POST',payload={'id':note['NoteId'],'text':note['NoteText']},role='write_note')
            read=self._http(p,a,'/api/notes/'+note['NoteId'],role='read_note')
            sql=self._sql(p,a,note)
            self._check(a,'事务写入',post.get('http_status') in (200,201) and (post.get('body') or {}).get('id')==note['NoteId'] and (post.get('body') or {}).get('text')==note['NoteText'],'本轮随机ID和内容由API提交。')
            self._check(a,'API读取一致',self._note_matches(read,note),'读取的ID与完整内容匹配。')
            self._check(a,'直接SQL一致',self._sql_matches(sql,note),'数据库直接查询同一条随机记录。')
            if self._require_checks(a):self._proof(p,'written',a,{'volume':before['volume'],'containers':before['containers']})
            return
        if action in {'check_api_persistence','check_stack_persistence','check_recovery'}:
            note=self._note(p)
            self._wait(p,a)
            live=self._http(p,a,'/health/live',role='live')
            read=self._http(p,a,'/api/notes/'+note['NoteId'],role='read_note')
            sql=self._sql(p,a,note)
            self._check(a,'API同值读回',self._note_matches(read,note),'仍为原随机ID和完整内容。')
            self._check(a,'直接SQL同值',self._sql_matches(sql,note),'原记录仍存在于本项目数据库。')
            written=p['_proof'].get('written',{})
            self._check(a,'本轮写入证据',written.get('note_id')==note['NoteId'] and written.get('config_hash')==p['config_hash'],'写入证据属于本轮与当前配置。')
            if action=='check_api_persistence':
                old=p['_proof'].get('recreated',{})
                self._check(a,'API已重新创建',bool(old) and old.get('containers',{}).get('api',{}).get('id')!=containers.get('api',{}).get('id') and bool(containers.get('api',{}).get('id')),'容器ID需改变。')
                self._check(a,'进程实例已改变',bool(old.get('instance_id')) and old['instance_id']!=(live.get('body') or {}).get('instance_id'),'instance_id需改变。')
                key='api_persistence'
            elif action=='check_stack_persistence':
                old=p['_proof'].get('down',{});up=p['_proof'].get('up',{})
                self._check(a,'整套down后up',bool(old) and bool(up) and up.get('at','')>old.get('at',''),'必须有本轮按序停止移除容器、重新启动证据。')
                self._check(a,'两个容器已重建',all(old.get('containers',{}).get(s,{}).get('id') and old.get('containers',{}).get(s,{}).get('id')!=containers.get(s,{}).get('id') and containers.get(s,{}).get('id') for s in ('api',p['service'])),'API和数据库容器ID均需改变。')
                self._check(a,'原命名卷未替换',bool(old.get('volume')) and old['volume']==before['volume']==written.get('volume'),'卷名、创建时间、驱动和归属标签保持一致。')
                key='stack_persistence'
            else:
                outage=p['_proof'].get('outage',{});restart=p['_proof'].get('restarted_db',{})
                self._check(a,'经过断线和恢复',bool(outage) and bool(restart) and restart.get('at','')>outage.get('at',''),'先观察真实中断，再启动数据库。')
                self._check(a,'API无需重建',outage.get('instance_id')==(live.get('body') or {}).get('instance_id') and bool(outage.get('instance_id')),'同一API进程恢复数据库访问。')
                key='recovery'
            if self._require_checks(a):self._proof(p,key,a,{'volume':before['volume'],'containers':before['containers'],
                                                          'instance_id':(live.get('body') or {}).get('instance_id')})
            return
        if action=='check_outage':
            note=self._note(p)
            live=self._http(p,a,'/health/live',role='live')
            ready=self._http(p,a,'/health/ready',role='outage_ready')
            read=self._http(p,a,'/api/notes/'+note['NoteId'],role='outage_read')
            self._check(a,'数据库确已停止',containers.get(p['service'],{}).get('status')=='exited' and 'stopped' in p['_proof'],'当前本实验数据库容器为停止状态。')
            self._check(a,'API仍存活',live.get('http_status')==200,'live仍为200。')
            self._check(a,'ready与数据均失败',ready.get('http_status')==503 and read.get('http_status')==503,'实际数据库访问均为503。')
            if self._require_checks(a):self._proof(p,'outage',a,{'instance_id':(live.get('body') or {}).get('instance_id'),
                                                             'volume':before['volume'],'containers':before['containers']})
            return
        if action=='verify':
            self._verify(p,a,before)
            return
        raise LabStop('该动作尚未完成执行连接，未记为通过。')

    def _verify(self,p,a,snapshot):
        proof=p['_proof'];note=self._note(p)
        live=self._http(p,a,'/health/live',role='live')
        ready=self._http(p,a,'/health/ready',role='ready')
        read=self._http(p,a,'/api/notes/'+note['NoteId'],role='read_note')
        sql=self._sql(p,a,note)
        self._check(a,'当前真实环境',ready.get('http_status')==200 and live.get('http_status')==200 and snapshot['containers'].get('api',{}).get('db_host')==p['service'],'最后仍需实际读取当前环境。')
        self._check(a,'当前API与SQL同值',self._note_matches(read,note) and self._sql_matches(sql,note),'同一随机记录通过两条访问路径核对。')
        self._check(a,'当前仍为原数据卷',bool(snapshot.get('volume')) and all(proof.get(k,{}).get('volume')==snapshot['volume'] for k in ('written','stack_persistence','recovery')),'当前卷身份与写入、重启和恢复链相同；删除后同名重建不能通过。')
        recovery=proof.get('recovery',{})
        self._check(a,'当前容器与已验证恢复一致',all(recovery.get('containers',{}).get(s,{}).get('id')==snapshot['containers'].get(s,{}).get('id') and bool(snapshot['containers'].get(s,{}).get('id')) for s in ('api',p['service'])) and recovery.get('instance_id')==(live.get('body') or {}).get('instance_id'),'最后一次已验证恢复之后的外部替换需要重新检查。')
        self._check(a,'初始故障观察','initial' in proof,'必须曾真正观察到API活着、API数据库访问失败而直接SQL成功。')
        for key,label in [('ready','修复生效'),('written','本轮写入'),('api_persistence','API重建保留'),
                          ('stack_persistence','整套重启保留'),('outage','运行中断线'),('recovery','运行中恢复')]:
            item=proof.get(key,{})
            ok=item.get('config_hash')==p['config_hash'] and bool(item.get('attempt_id'))
            if key not in ('ready',):ok=ok and item.get('note_id')==note['NoteId']
            self._check(a,label,ok,'证据需要属于当前项目、配置和本轮记录。')
        order=['initial','ready','written','api_persistence','stack_persistence','outage','recovery']
        times=[proof.get(k,{}).get('at','') for k in order]
        self._check(a,'完整链按次序发生',all(times) and times==sorted(times),'初始观察、修复、写入、两种重建、断线恢复不能从不同轮次乱序拼接。')
        known=self._evidence_ids(p['id'])
        roles=set()
        for rid in p['selected_evidence']:
            pair=known.get(rid)
            if pair and pair[0]['id']==proof.get('initial',{}).get('attempt_id'):
                role=pair[1].get('role')
                if role in {'ready_failure','api_logs','direct_sql'}:roles.add(role)
        self._check(a,'两条不同实际诊断证据',len(roles)>=2,'请选择初始观察中的HTTP失败、日志或直接SQL，至少两种。')
        self._check(a,'预测与因果说明已保存',bool(p['prediction'].strip()) and bool(p['explanation'].strip()),'仅确认文本存在，内容正确性仍需人工评阅。')
        # Independent unpredictable probe tests dynamic write/read behavior; it
        # never replaces the learner's note or supplies lifecycle proof.
        probe={'NoteId':'audit-'+secrets.token_hex(12),'NoteText':'probe-'+secrets.token_hex(24)}
        a['verification_probe']={'id':probe['NoteId'],'text':probe['NoteText'],'purpose':'独立随机验收探针，不替代主记录与重建链'}
        post=self._http(p,a,'/api/notes',method='POST',payload={'id':probe['NoteId'],'text':probe['NoteText']},role='verification_probe_write')
        probe_read=self._http(p,a,'/api/notes/'+probe['NoteId'],role='verification_probe_read')
        probe_sql=self._sql(p,a,probe)
        self._check(a,'新随机验收探针',post.get('http_status')==201 and self._note_matches(probe_read,probe) and self._sql_matches(probe_sql,probe),'新ID与新内容经实际写入、API和直接SQL交叉核对。')
        if self._require_checks(a,'本项目完整真实证据链通过；因果解释已保存，尚未经人工评阅。新条件任务与长期掌握另行记录。'):
            self._proof(p,'verified',a)
