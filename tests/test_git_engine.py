"""Real Git behavior tests; no mocked git status, index, commits or clones."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from engine import AppError
from git_engine import GitEngine,definition


@unittest.skipUnless(shutil.which('git'),'real git is required')
class GitEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='CareerGym Git 中文 ')
        self.root=Path(self.temp.name);self.e=GitEngine(self.root)
        self.p=self.e.prepare(self.payload())['project'];self.pid=self.p['id'];self.d=definition('orders')

    def tearDown(self):self.e.close();self.temp.cleanup()
    def payload(self,**kw):return {'expected_revision':self.e.state['revision'],**kw}
    def action(self,name,**kw):return self.e.action(self.payload(project_id=self.pid,action=name,**kw))
    def save(self,files=None,**kw):return self.e.save(self.payload(project={'id':self.pid,**kw,**({'files':files} if files is not None else {})}))
    def git(self,*args):
        result=self.e._git(Path(self.p['path']),list(args),[])
        self.assertEqual(result['returncode'],0,result)
        return result['stdout']
    def initial(self):
        self.assertEqual(self.action('init')['attempt']['status'],'completed')
        self.save({'.gitignore':'.env\noutput/\n'})
        self.action('stage',paths=['README.md','.gitignore',self.d['data_file'],self.d['program_file']])
        self.assertEqual(self.action('commit',message='Deliver original reproducible input')['attempt']['status'],'completed')
    def finish(self):
        self.save({self.d['data_file']:self.d['target_data'],'README.md':self.d['readme']+'\n这次修订数量，并保留其他行；按上面的命令复现。\n'})
        self.action('stage',paths=[self.d['data_file'],'README.md'])
        self.action('commit',message='Revise quantity and handoff instructions')
        self.action('ignore_demo')
        return self.action('verify')

    def test_orders_and_inventory_real_commits_fresh_checkout_and_inspect(self):
        for variant in ('orders','inventory'):
            with self.subTest(variant=variant):
                if variant=='inventory':
                    self.p=self.e.new_task(self.payload())['project'];self.pid=self.p['id'];self.d=definition(variant)
                self.initial();result=self.finish();a=result['attempt']
                self.assertEqual(a['status'],'passed',a)
                self.assertEqual(a['actual'],self.d['expected_result'])
                self.assertEqual(a['commit'],a['checkout_commit'])
                self.assertNotEqual(Path(a['checkout_path']),Path(self.p['path']))
                self.assertTrue((Path(a['checkout_path'])/'.git').is_dir())
                inspected=self.action('inspect')['project']
                self.assertEqual(inspected['status'],'passed')
                self.assertFalse(inspected['validation']['stale'])
        self.assertEqual(len(self.e.state['projects']),2)

    def test_local_exclude_is_not_a_portable_committed_ignore_rule(self):
        self.action('init')
        exclude=Path(self.p['path'])/'.git'/'info'/'exclude'
        exclude.write_text(exclude.read_text()+'\n.env\noutput/\n')
        self.e.bootstrap()
        self.action('stage',paths=['README.md','.gitignore',self.d['data_file'],self.d['program_file']])
        self.action('commit',message='Original with local exclusions only')
        a=self.finish()['attempt']
        self.assertEqual(a['status'],'failed')
        self.assertFalse(next(c for c in a['checks'] if c['name']=='portable_ignore_rules')['passed'])

    def test_stage_keeps_snapshot_and_unstage_preserves_edits(self):
        self.initial();data=self.d['data_file']
        self.save({data:self.d['target_data']});self.action('stage',paths=[data])
        newer=self.d['target_data'].replace('A05,便签,7,confirmed','A05,便签,8,confirmed')
        self.save({data:newer});i=self.action('inspect')['project']['inspection']
        row=next(f for f in i['file_states'] if f['path']==data)
        self.assertEqual(row['head'],self.d['seed_data']);self.assertEqual(row['index'],self.d['target_data']);self.assertEqual(row['worktree'],newer)
        self.action('unstage',paths=[data]);self.assertEqual((Path(self.p['path'])/data).read_text(),newer)
        self.assertEqual(self.git('diff','--cached'),'')

    def test_initial_unstage_is_real_and_does_not_delete_worktree(self):
        self.action('init');self.action('stage',paths=['README.md'])
        r=self.action('unstage',paths=['README.md'])
        self.assertEqual(r['attempt']['status'],'completed')
        self.assertEqual(self.git('ls-files'),'')
        self.assertEqual((Path(self.p['path'])/'README.md').read_text(),self.d['readme'])

    def test_small_prior_commit_is_accepted_not_forced_root_template(self):
        self.action('init');self.action('stage',paths=['README.md']);self.action('commit',message='Add initial running instructions')
        self.save({'.gitignore':'.env\noutput/\n'});self.action('stage',paths=['.gitignore',self.d['data_file'],self.d['program_file']]);self.action('commit',message='Deliver complete original inputs')
        self.assertEqual(self.finish()['attempt']['status'],'passed')

    def test_two_document_commits_do_not_pass_data_change(self):
        self.initial();self.save({'README.md':self.d['readme']+'\n仅修改说明。\n'});self.action('stage',paths=['README.md']);self.action('commit',message='Only edit documentation');self.action('ignore_demo')
        r=self.action('verify')['attempt'];self.assertEqual(r['status'],'failed')
        self.assertFalse(next(c for c in r['checks'] if c['name']=='final_tree')['passed'])

    def test_readonly_provided_program_cannot_be_replaced_or_executed(self):
        with self.assertRaises(AppError):self.save({self.d['program_file']:'print("pretend")'})
        marker=self.root/'should-not-exist'
        (Path(self.p['path'])/self.d['program_file']).write_text(f'open({str(marker)!r},"w").write("bad")')
        self.e.bootstrap();r=self.action('run')['attempt']
        self.assertEqual(r['error_code'],'provided_code_changed');self.assertFalse(marker.exists())

    def test_bad_paths_and_symlink_stop_without_outside_writes(self):
        self.action('init')
        for paths in [['../outside'],['--all'],[{}]]:
            with self.subTest(paths=paths),self.assertRaises(AppError):self.action('stage',paths=paths)
        target=self.root/'outside.txt';target.write_text('untouched')
        link=Path(self.p['path'])/'README.md';link.unlink();link.symlink_to(target)
        with self.assertRaises(AppError):self.save({'README.md':'changed'})
        self.assertEqual(target.read_text(),'untouched')

    def test_parent_symlink_does_not_create_project_elsewhere(self):
        other=self.root/'outside';other.mkdir();labs=self.e.labs
        shutil.rmtree(labs);labs.symlink_to(other,target_is_directory=True)
        with self.assertRaises(AppError):self.e.prepare(self.payload())
        self.assertEqual(list(other.iterdir()),[])

    def test_local_git_config_and_hook_directories_are_rejected(self):
        self.action('init');config=Path(self.p['path'])/'.git'/'config';original=config.read_text()
        config.write_text(original+'\n[core]\n\thooksPath = /tmp/untrusted\n')
        with self.assertRaises(AppError):self.action('inspect')
        config.write_text(original);(self.e.hooks/'pre-commit').write_text('do not run')
        r=self.action('inspect')['attempt'];self.assertEqual(r['status'],'incomplete')
        self.assertNotEqual(r['status'],'completed')

    def test_external_edit_conflicts_and_preserves_both_versions(self):
        external=Path(self.p['path'])/'README.md';external.write_text('outside edit')
        before=self.e.state['revision']
        with self.assertRaises(AppError) as caught:self.save({'README.md':'page edit'})
        self.assertEqual(caught.exception.status,409);self.assertEqual(external.read_text(),'outside edit');self.assertGreater(self.e.state['revision'],before)

    def test_old_revision_cannot_overwrite_new_save(self):
        old=self.e.state['revision'];self.save(prediction='先预测')
        with self.assertRaises(AppError):self.e.save({'expected_revision':old,'project':{'id':self.pid,'prediction':'stale'}})
        self.assertEqual(self.e.state['projects'][self.pid]['prediction'],'先预测')

    def test_assume_unchanged_cannot_hide_worktree_changes(self):
        self.initial();self.finish();self.git('update-index','--assume-unchanged','README.md')
        (Path(self.p['path'])/'README.md').write_text(self.d['readme']+'\nhidden edit\n')
        self.e.bootstrap();a=self.action('verify')['attempt']
        self.assertEqual(a['status'],'failed');self.assertFalse(next(c for c in a['checks'] if c['name']=='clean_worktree')['passed'])

    def test_missing_repository_identity_marks_current_validation_stale(self):
        self.initial();self.finish();marker=Path(self.p['path'])/'.git'/'careergym-owner';marker.write_text('wrong')
        p=self.e.bootstrap()['state']['projects'][self.pid]
        self.assertEqual(p['status'],'needs_recheck');self.assertTrue(p['validation']['stale']);self.assertEqual(p['read_error']['code'],'repository_identity')

    def test_ignore_demo_real_tracked_file_and_main_repo_unchanged(self):
        self.initial();before=self.e.state['projects'][self.pid]['inspection']['digest']
        r=self.action('ignore_demo');self.assertEqual(r['attempt']['status'],'completed');self.assertTrue(r['attempt']['actual']['still_tracked'])
        self.assertEqual(before,r['project']['inspection']['digest'])
        self.assertFalse((Path(self.p['path'])/'tracked.txt').exists())

    def test_help_new_project_and_restart_keep_distinct_records(self):
        self.e.help(self.payload(project_id=self.pid,level=3));self.save(prediction='我认为是原始输入',commit_message='保留提交目的')
        new=self.e.new_task(self.payload())['project'];self.assertEqual(new['help_level'],0)
        self.e.close();self.e=GitEngine(self.root)
        self.assertEqual(self.e.state['projects'][self.pid]['commit_message'],'保留提交目的');self.assertTrue(self.e.state['projects'][self.pid]['answer_viewed'])
        self.assertEqual(len(self.e.state['projects']),2)

    def test_inflight_recovery_is_unknown_and_does_not_replay(self):
        state=copy.deepcopy(self.e.state);state['projects'][self.pid]['inflight']={'id':'unknown-run','project_id':self.pid,'action':'commit','created_at':'earlier','status':'running'};self.e._persist(state);old=state['revision'];self.e.close();self.e=GitEngine(self.root)
        a=self.e.state['history'][-1];self.assertEqual(a['status'],'incomplete');self.assertEqual(a['id'],'unknown-run');self.assertGreater(self.e.state['revision'],old)
        self.assertFalse((Path(self.p['path'])/'.git').exists())

    def test_corrupt_state_preserved_without_reset(self):
        self.e.close();path=self.e.state_path;path.write_text('{bad')
        with self.assertRaises(RuntimeError):GitEngine(self.root)
        self.assertEqual(path.read_text(),'{bad')

    def test_missing_git_keeps_files_but_never_passes(self):
        self.e.git=None;r=self.action('init')['attempt'];self.assertEqual(r['status'],'incomplete');self.assertEqual(r['error_code'],'git_unavailable')
        self.assertTrue((Path(self.p['path'])/self.d['program_file']).is_file())

    def test_timeout_and_close_stop_real_processes(self):
        commands=[];r=self.e._cmd([sys.executable,'-c','import time; time.sleep(20)'],self.root,commands,timeout=.1)
        self.assertTrue(r['timed_out']);self.assertNotEqual(r['returncode'],0)
        box=[];thread=threading.Thread(target=lambda:box.append(self.e._cmd([sys.executable,'-c','import time; time.sleep(20)'],self.root,[],timeout=30)));thread.start()
        deadline=time.monotonic()+3
        while not self.e.processes and time.monotonic()<deadline:time.sleep(.01)
        self.e.close();thread.join(3);self.assertFalse(thread.is_alive());self.assertNotEqual(box[0]['returncode'],0)

    def test_edit_during_verification_cannot_be_new_pass(self):
        self.initial();self.finish();original=self.e._run_report
        def edited(p,path,commands):
            result=original(p,path,commands)
            if path!=Path(self.p['path']):(Path(self.p['path'])/'README.md').write_text(self.d['readme']+'\nraced edit\n')
            return result
        with patch.object(self.e,'_run_report',side_effect=edited):a=self.action('verify')['attempt']
        self.assertEqual(a['status'],'incomplete');self.assertTrue(a['stale'])

if __name__=='__main__':unittest.main()
