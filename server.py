"""Loopback HTTP transport for the local CareerGym learning workspace."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import sys
import threading
from urllib.parse import parse_qs, unquote, urlsplit

from engine import AppError, LearningEngine
from sql_engine import SqlEngine
from docker_engine import DockerEngine
from workspace import APP_VERSION, workspace_identity
from feedback import FeedbackStore
from git_engine import GitEngine
from catalog import build_catalog
from rules_engine import RulesEngine
from portfolio_core import catalog as project_catalog, load_guide, project_file, PortfolioError

WEB_ROOT=Path(__file__).resolve().parent/'web'


class UnavailableCourse:
    """Keep a damaged course isolated without resetting any learner files."""
    def __init__(self, root, label):
        self.root = root
        self.label = label

    def close(self):
        pass

    def __getattr__(self, name):
        raise AppError('course_unavailable',
                       f'{self.label} 工作台未能读取记录，原文件已保留。其他课程仍可使用；修复记录后重启，或选择新的数据目录。', 503)


class LearningServer(ThreadingHTTPServer):
    daemon_threads=False
    allow_reuse_address=True

    def __init__(self,address,data_dir):
        self.root=Path(data_dir).resolve()
        self.workspace_id=workspace_identity(self.root)
        self.session_id=secrets.token_urlsafe(24)
        self.closed=threading.Event()
        self.token=secrets.token_urlsafe(32)
        self.preview=os.environ.get('CAREERGYM_PREVIEW')=='1'
        # Bind before creating engines: a busy port cannot leave running engines.
        super().__init__(address,Handler)
        for attribute, cls, label in (
                ('engine',LearningEngine,'Python'),
                ('sql_engine',SqlEngine,'SQL'),
                ('docker_engine',DockerEngine,'Docker'),
                ('git_engine',GitEngine,'Git'),
                ('rules_engine',RulesEngine,'规则')):
            try:
                engine=cls(self.root)
            except Exception as exc:
                sys.stderr.write(f'CareerGym {label} initialization failed: {type(exc).__name__}; original records preserved.\n')
                engine=UnavailableCourse(self.root,label)
            setattr(self,attribute,engine)
        try:
            self.feedback_store=FeedbackStore(self.root)
        except Exception as exc:
            sys.stderr.write(f'CareerGym feedback initialization failed: {type(exc).__name__}; original records preserved.\n')
            self.feedback_store=None

    def bootstrap(self, course):
        engine={'python':self.engine,'sql':self.sql_engine,'docker':self.docker_engine,'git':self.git_engine,'rules':self.rules_engine}[course]
        data=engine.bootstrap()
        data['token']=self.token
        data['app_version']=APP_VERSION
        data['workspace']={'id':self.workspace_id,'course':course,
                           'session_id':self.session_id,'storage_version':1}
        return data

    def server_close(self):
        self.closed.set()
        try:
            for attr in ('engine','sql_engine','docker_engine','git_engine','rules_engine'):
                engine=getattr(self,attr,None)
                if engine is not None:
                    try:engine.close()
                    except Exception as exc:
                        sys.stderr.write(f'CareerGym close failed: {type(exc).__name__}\n')
        finally:
            super().server_close()


class Handler(BaseHTTPRequestHandler):
    server_version='CareerGym/3.8'

    def _feedback(self):
        if self.server.feedback_store is None:
            raise AppError('feedback_unavailable','卡点记录暂时无法打开；课程仍可使用，已有记录没有被清空。',503)
        return self.server.feedback_store

    def setup(self):
        super().setup()
        # A half-sent local request cannot hold orderly shutdown indefinitely.
        self.connection.settimeout(10.0)

    def log_message(self,fmt,*args):
        # No request bodies, learner code, query secrets or session tokens in logs.
        sys.stderr.write(f'[{self.log_date_time_string()}] {self.command} {urlsplit(self.path).path}\n')

    def _guard(self,write=False):
        if self.server.closed.is_set():raise AppError('server_closing','程序正在关闭。',503)
        host=self.headers.get('Host','').strip()
        try:
            parsed=urlsplit('http://'+host)
            hostname=parsed.hostname;port=parsed.port
        except ValueError:
            raise AppError('invalid_host','访问地址不正确。',403)
        if not self.server.preview and (hostname not in {'127.0.0.1','localhost','::1'} or port!=self.server.server_port):
            raise AppError('invalid_host','请通过本机启动器显示的地址打开。',403)
        allowed={host.lower()}
        if self.server.preview:
            proxy=self.headers.get('X-Forwarded-Host','').split(',')[0].strip().lower()
            if proxy:allowed.add(proxy)
        origin=self.headers.get('Origin')
        if origin:
            parts=urlsplit(origin)
            if parts.scheme not in {'http','https'} or parts.netloc.lower() not in allowed:
                raise AppError('origin_rejected','拒绝来自其他网站的请求。请重新打开本课页面。',403)
        if self.headers.get('Sec-Fetch-Site')=='cross-site':
            raise AppError('origin_rejected','拒绝来自其他网站的请求。',403)
        workspace=self.headers.get('X-CareerGym-Workspace')
        if workspace is not None and not secrets.compare_digest(workspace,self.server.workspace_id):
            raise AppError('workspace_changed','这个地址已连接另一份工作区。原草稿仍保留；请下载草稿并重新打开页面，确认目标工作区后再编辑。',409)
        if write:
            if not secrets.compare_digest(self.headers.get('X-CareerGym-Token',''),self.server.token):
                raise AppError('token_required','页面连接已过期，请刷新后保留或恢复草稿。',403)

    def _send(self,status,data,content_type='application/json; charset=utf-8',filename=None):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'self'")
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass

    def _error(self,exc):
        if isinstance(exc,AppError):
            payload={'code':exc.code,'message':exc.message}
            if exc.details is not None:payload['details']=exc.details
            self._send(exc.status,{'error':payload})
        else:
            self._send(500,{'error':{'code':'server_error','message':'程序未能完成这个操作；已保存的记录仍保留。请重试或查看终端。'}})
            sys.stderr.write(f'CareerGym operation error: {type(exc).__name__}: {exc}\n')

    def do_GET(self):
        try:
            self._guard()
            request=urlsplit(self.path);query=parse_qs(request.query)
            def value(key):return query.get(key,[''])[0]
            if request.path=='/api/catalog':
                self._send(200,build_catalog())
            elif request.path in {'/api/projects','/api/projects/guide','/api/projects/file'}:
                try:
                    if request.path=='/api/projects': data=project_catalog()
                    elif request.path=='/api/projects/guide': data=load_guide(value('id'))
                    else: data=project_file(value('id'),value('path'))
                except PortfolioError as exc:
                    raise AppError('project_materials_unavailable',str(exc),400)
                self._send(200,data)
            elif request.path=='/api/rules/bootstrap':
                self._send(200,self.server.bootstrap('rules'))
            elif request.path=='/api/rules/attempt':
                self._send(200,self.server.rules_engine.get_attempt(value('id')))
            elif request.path=='/api/rules/export':
                self._send(200,self.server.rules_engine.export(),filename='careergym-rules-evidence.json')
            elif request.path=='/api/git/bootstrap':
                self._send(200,self.server.bootstrap('git'))
            elif request.path=='/api/git/attempt':
                self._send(200,self.server.git_engine.get_attempt(value('id')))
            elif request.path=='/api/git/export':
                self._send(200,self.server.git_engine.export(),filename='careergym-git-evidence.json')
            elif request.path=='/api/feedback':
                self._send(200,self._feedback().list_entries(value('course') or None))
            elif request.path=='/api/feedback/export':
                course=value('course') or None
                if course is not None and course not in {'python','sql','docker','git','rules'}:
                    raise AppError('invalid_course','请选择Python、SQL、Docker、Git或规则课程。')
                data=self._feedback().export()
                if course is not None:data['entries']=[entry for entry in data['entries'] if entry['course']==course]
                self._send(200,data,filename='careergym-learning-feedback.json')
            elif request.path=='/api/bootstrap':
                self._send(200,self.server.bootstrap('python'))
            elif request.path=='/api/sql/bootstrap':
                self._send(200,self.server.bootstrap('sql'))
            elif request.path=='/api/sql/attempt':self._send(200,self.server.sql_engine.get_attempt(value('id')))
            elif request.path=='/api/sql/export':
                self._send(200,self.server.sql_engine.export(),filename='careergym-sql-learning-backup.json')
            elif request.path=='/api/docker/bootstrap':
                self._send(200,self.server.bootstrap('docker'))
            elif request.path=='/api/docker/job':self._send(200,self.server.docker_engine.get_job(value('id')))
            elif request.path=='/api/docker/attempt':self._send(200,self.server.docker_engine.get_attempt(value('id')))
            elif request.path=='/api/docker/export':
                self._send(200,self.server.docker_engine.export(),filename='careergym-docker-evidence.json')
            elif request.path=='/api/attempt':self._send(200,self.server.engine.get_attempt(value('id')))
            elif request.path=='/api/download':
                name,data=self.server.engine.download(value('task_id'),value('file'))
                self._send(200,data,'text/plain; charset=utf-8',name)
            elif request.path=='/api/export':
                self._send(200,self.server.engine.export(),filename='careergym-learning-backup.json')
            elif request.path.startswith('/api/'):
                raise AppError('not_found','接口不存在。',404)
            else:
                relative=({'/sql':'sql.html','/sql/':'sql.html','/docker':'docker.html','/docker/':'docker.html',
                           '/projects':'projects.html','/projects/':'projects.html','/skills':'market.html','/skills/':'market.html','/market':'market.html','/market/':'market.html',
                           '/rules':'rules.html','/rules/':'rules.html','/git':'git.html','/git/':'git.html','/catalog':'catalog.html','/catalog/':'catalog.html'}.get(request.path)
                          or unquote(request.path).lstrip('/') or 'index.html')
                path=(WEB_ROOT/relative).resolve()
                if not path.is_relative_to(WEB_ROOT) or not path.is_file():raise AppError('not_found','页面不存在。',404)
                if path.suffix not in {'.html','.js','.css','.svg','.ico','.png','.woff','.woff2'}:raise AppError('not_found','文件不存在。',404)
                media=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
                if path.suffix in {'.html','.js','.css','.svg'}:media+='; charset=utf-8'
                self._send(200,path.read_bytes(),media)
        except Exception as exc:self._error(exc)

    def do_POST(self):
        try:
            self._guard(write=True)
            if self.headers.get('Content-Type','').split(';')[0].strip()!='application/json':raise AppError('invalid_json','请求需要JSON格式。',415)
            try:length=int(self.headers.get('Content-Length','0'))
            except ValueError:raise AppError('invalid_json','请求长度不正确。')
            if not 0<length<=1_500_000:raise AppError('request_too_large','请求过大或为空。',413)
            try:payload=json.loads(self.rfile.read(length).decode('utf-8'))
            except (ValueError,UnicodeError):raise AppError('invalid_json','请求JSON无法读取。')
            if not isinstance(payload,dict):raise AppError('invalid_json','请求需要JSON对象。')
            path=urlsplit(self.path).path;engine=self.server.engine
            if path=='/api/feedback':
                payload['app_version']=APP_VERSION
                result=self._feedback().record(payload)
            elif path=='/api/rules/save':result=self.server.rules_engine.save(payload)
            elif path=='/api/rules/run':result=self.server.rules_engine.run(payload)
            elif path=='/api/rules/help':result=self.server.rules_engine.help(payload)
            elif path=='/api/rules/new-task':result=self.server.rules_engine.new_task(payload)
            elif path=='/api/git/prepare':result=self.server.git_engine.prepare(payload)
            elif path=='/api/git/save':result=self.server.git_engine.save(payload)
            elif path=='/api/git/action':result=self.server.git_engine.action(payload)
            elif path=='/api/git/help':result=self.server.git_engine.help(payload)
            elif path=='/api/git/new-task':result=self.server.git_engine.new_task(payload)
            elif path=='/api/save':result=engine.save(payload)
            elif path=='/api/sql/save':result=self.server.sql_engine.save(payload)
            elif path=='/api/sql/run':result=self.server.sql_engine.run(payload.get('task_id'),payload.get('mode','run'))
            elif path=='/api/sql/help':result=self.server.sql_engine.help(payload.get('task_id'),payload.get('level'))
            elif path=='/api/sql/new-task':result=self.server.sql_engine.new_task()
            elif path=='/api/docker/prepare':result=self.server.docker_engine.prepare(payload)
            elif path=='/api/docker/save':result=self.server.docker_engine.save(payload)
            elif path=='/api/docker/action':result=self.server.docker_engine.action(payload)
            elif path=='/api/docker/help':result=self.server.docker_engine.help(payload)
            elif path=='/api/docker/new-task':result=self.server.docker_engine.new_task(payload)
            elif path=='/api/run':result=engine.run(payload.get('task_id'),payload.get('mode','run'))
            elif path=='/api/demo':result=engine.demo()
            elif path=='/api/help':result=engine.help(payload.get('task_id'),payload.get('level'))
            elif path=='/api/new-task':result=engine.new_task()
            elif path=='/api/open-folder':result=engine.open_folder(payload.get('task_id'))
            else:raise AppError('not_found','接口不存在。',404)
            self._send(200,result)
        except Exception as exc:self._error(exc)

    def do_OPTIONS(self):
        self._send(403,{'error':{'code':'origin_rejected','message':'不支持跨网站调用。'}})


def create_server(data_dir,host='127.0.0.1',port=8765):
    if host not in {'127.0.0.1','localhost','::1'} and os.environ.get('CAREERGYM_PREVIEW')!='1':
        raise ValueError('本地学习程序默认只监听回环地址；非回环仅供显式预览模式。')
    return LearningServer((host,int(port)),data_dir)
