"""Persistence and policy tests. No fake transport output is Docker evidence."""
import json
from pathlib import Path
import tempfile
import time
import unittest

from docker_engine import DockerEngine
from engine import AppError


class BlockedTransport:
    real_docker=False
    def environment(self):
        return {'status':'blocked','installed':False,'daemon':False,'compose':False,'linux':False,
                'summary':'测试替身：无Docker引擎','records':[{'kind':'command','command':'docker version','exit_code':None,'stderr':'not installed'}]}
    def close(self):pass


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.engine=DockerEngine(self.folder.name,transport=BlockedTransport())
        self.project=self.engine.prepare({'expected_revision':0})['project']

    def tearDown(self):
        self.engine.close();self.folder.cleanup()

    def save(self,**changes):
        return self.engine.save({'expected_revision':self.engine.get_state()['revision'],
                                'project':{'id':self.project['id'],**changes}})

    def test_prepare_isolated_files_and_no_password_in_state(self):
        p=self.project;path=Path(p['path'])
        values=dict(line.split('=',1) for line in (path/'.env').read_text().splitlines())
        self.assertTrue((path/'api/app.py').is_file());self.assertTrue((path/'lab-manifest.json').is_file())
        self.assertIn('DB_HOST: localhost',p['compose'])
        self.assertNotIn(values['LAB_DB_PASSWORD'],json.dumps(self.engine.bootstrap()))
        self.assertEqual(p['validation']['status'],'incomplete')

    def test_nonempty_directory_not_overwritten(self):
        target=Path(self.folder.name)/'existing';target.mkdir();(target/'important.txt').write_text('keep')
        with self.assertRaises(AppError):self.engine.prepare({'expected_revision':self.engine.get_state()['revision'],'path':str(target)})
        self.assertEqual((target/'important.txt').read_text(),'keep')

    def test_configuration_change_is_saved_but_not_applied(self):
        changed=self.project['compose'].replace('DB_HOST: localhost','DB_HOST: db')
        p=self.save(compose=changed)['state']['projects'][self.project['id']]
        self.assertEqual((Path(p['path'])/'compose.yaml').read_text(),changed)
        self.assertEqual(p['validation']['status'],'stale');self.assertIsNone(p['applied_hash'])

    def test_conflict_does_not_overwrite(self):
        revision=self.engine.get_state()['revision'];self.save(prediction='my prediction')
        with self.assertRaises(AppError) as ctx:self.engine.save({'expected_revision':revision,'project':{'id':self.project['id'],'prediction':'old tab'}})
        self.assertEqual(ctx.exception.status,409)
        self.assertEqual(self.engine.get_state()['projects'][self.project['id']]['prediction'],'my prediction')

    def test_external_file_change_conflicts_before_browser_overwrite(self):
        revision=self.engine.get_state()['revision'];path=Path(self.project['path'])/'compose.yaml'
        external=self.project['compose'].replace('DB_HOST: localhost','DB_HOST: other')
        path.write_text(external)
        with self.assertRaises(AppError) as ctx:self.engine.save({'expected_revision':revision,'project':{'id':self.project['id'],'compose':self.project['compose']}})
        self.assertEqual(ctx.exception.status,409);self.assertEqual(path.read_text(),external)

    def test_invalid_port_rejects_entire_save(self):
        before=self.engine.get_state();original=(Path(self.project['path'])/'compose.yaml').read_text()
        with self.assertRaises(AppError):self.save(compose='changed',port=1,prediction='discard')
        self.assertEqual(self.engine.get_state(),before)
        self.assertEqual((Path(self.project['path'])/'compose.yaml').read_text(),original)

    def test_help_monotonic_and_store_variant_independent(self):
        self.engine.help({'project_id':self.project['id'],'level':3})
        self.engine.help({'project_id':self.project['id'],'level':1})
        old=self.engine.get_state()['projects'][self.project['id']]
        self.assertEqual(old['help_level'],3);self.assertTrue(old['answer_viewed'])
        new=self.engine.new_task({'expected_revision':self.engine.get_state()['revision']})['project']
        self.assertEqual(new['service'],'store');self.assertEqual(new['port'],18081)
        self.assertEqual(new['prediction'],'');self.assertEqual(new['help_level'],0)
        self.assertIn('DB_HOST: db',new['compose']);self.assertNotEqual(new['project_name'],old['project_name'])

    def test_fake_or_missing_engine_never_passes(self):
        result=self.engine.action({'expected_revision':self.engine.get_state()['revision'],'project_id':self.project['id'],'action':'start'})
        for _ in range(100):
            result=self.engine.get_job(result['job']['id'])
            if result['job']['status'] in ('completed','failed'):break
            time.sleep(.01)
        self.assertEqual(result['attempt']['status'],'incomplete')
        self.assertFalse(result['attempt']['real_execution'])
        self.assertEqual(self.engine.get_state()['projects'][self.project['id']]['validation']['status'],'incomplete')

    def test_arbitrary_evidence_and_shell_action_rejected(self):
        with self.assertRaises(AppError):self.save(selected_evidence=['invented:r001'])
        with self.assertRaises(AppError):self.engine.action({'expected_revision':self.engine.get_state()['revision'],'project_id':self.project['id'],'action':'docker volume prune'})

    def test_reopen_keeps_drafts_and_marks_current_environment_unknown(self):
        self.save(prediction='which host?',explanation='localhost depends on caller')
        self.engine.close();self.engine=DockerEngine(self.folder.name,transport=BlockedTransport())
        project=self.engine.get_state()['projects'][self.project['id']]
        self.assertEqual(project['prediction'],'which host?')
        self.assertEqual(project['environment']['status'],'unknown')


if __name__=='__main__':unittest.main()
