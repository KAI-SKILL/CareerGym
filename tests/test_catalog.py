"""Original scope preservation and route-selection behavior of the read-only map."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

import catalog


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads(catalog.PLAN_PATH.read_text(encoding='utf-8'))
        cls.data = catalog.build_catalog()

    def test_original_scope_and_full_requirements_are_preserved(self):
        self.assertEqual(self.data['counts'], {'domains':24,'stages':47,'requirements':120,'routes':5,'units':13})
        for key, source in [('domains','domains'),('stages','capability_stage_nodes'),('requirements','coverage_rows'),('routes','routes')]:
            for actual, expected in zip(self.data[key], self.original[source]):
                for field, value in expected.items():
                    self.assertEqual(actual[field], value, (key, actual.get('id', actual.get('old_id')), field))
        self.assertEqual({r['old_id'] for r in self.data['requirements']},{f'Q{i:03d}' for i in range(1,121)})
        for domain in self.data['domains']:
            self.assertEqual(set(domain['requirement_ids']),set(domain['old_ids']))

    def test_frozen_plan_files_keep_the_original_bytes(self):
        expected={
            'capability_domains_detail.md':'4148251f04e6153277ec2bbe956e0aca008866bbe4b78a250cfc7ec327b54723',
            'capability_map.json':'9fdbaceb0eb379b3257b066b9376bcb1fffbbf7f6fe9dcf2929fcf2f4c991bd1',
            'coverage_120_detail.md':'700d0b604325684c11cce864552ff158381bf182fd4527b6dc285ae1a0de17db',
            'creation_execution_plan.md':'c4f88555b1aeba59b5e7eb55ca02582dcb04ac26f666852da8d4deb7b697a28f',
            'docker_pilot.md':'1cf572be1e8aed90ca5a768fe8af4b1eb2e0ade8862cd7c897263052392a4f45',
            'planning_validation.json':'aa83f436f04c615cff197cc46c92dc2c755d271333b696daa8afe511e0f85c1a',
            'sql_pilot.md':'d3582a44122ca6d9b374265eaffa294e878f0af9939281da1e39d46d673407bf',
        }
        for filename,digest in expected.items():
            self.assertEqual(hashlib.sha256((catalog.PLAN_PATH.parent/filename).read_bytes()).hexdigest(),digest,filename)

    def test_samples_never_mark_domain_requirement_or_mastery_complete(self):
        for kind in ['domains','stages','requirements']:
            self.assertTrue(all(item['implementation']['full_scope_completed'] is False for item in self.data[kind]))
        self.assertEqual({unit['href'] for unit in self.data['units']},{'/','/sql','/docker','/git',
                         '/rules?unit=minutes','/rules?unit=tickets','/rules?unit=batch',
                         '/projects?project=ops-data-pipeline','/projects?project=support-ticket-api',
                         '/projects?project=delivery-risk-ml','/projects?project=shift-quality-lab',
                         '/projects?project=shift-allocation-pg','/projects?project=roster-optimizer'})
        self.assertEqual([u['id'] for u in self.data['units'] if 'S06' in u['stage_ids']],['GIT-P01'])
        self.assertFalse(any('S11' in u['stage_ids'] for u in self.data['units']))
        d01=next(d for d in self.data['domains'] if d['id']=='D01')
        self.assertEqual(d01['implementation']['status'],'有局部单元')
        unbuilt=next(d for d in self.data['domains'] if d['id']=='D23')
        self.assertEqual(unbuilt['implementation']['unit_ids'],[])

    def test_rules_link_only_their_explicit_source_requirement(self):
        requirements={r['old_id']:r for r in self.data['requirements']}
        stages={s['id']:s for s in self.data['stages']}
        domains={d['id']:d for d in self.data['domains']}
        expected={'minutes':'Q002','tickets':'Q003','batch':'Q004'}
        rules=[u for u in self.data['units'] if u['course']=='rules']
        self.assertEqual({u['unit_key'] for u in rules},set(expected))
        for unit in rules:
            key=unit['unit_key'];source=expected[key]
            self.assertEqual(unit['source_requirement_ids'],[source])
            self.assertEqual(unit['href'],f'/rules?unit={key}')
            self.assertEqual(unit['stage_ids'],['S02'])
            self.assertEqual(unit['domain_ids'],['D02'])
            self.assertEqual(unit['source_scope'],'partial')
            self.assertFalse(unit['full_scope_completed'])
            self.assertEqual({(v['id'],v['kind']) for v in unit['task_variants']},
                             {(f'{key}-{kind}',kind) for kind in ['main','transfer','extension']})
            self.assertIn(unit['id'],requirements[source]['implementation']['related_unit_ids'])
            self.assertIn(unit['id'],stages['S02']['implementation']['unit_ids'])
            self.assertIn(unit['id'],domains['D02']['implementation']['unit_ids'])
            for requirement in self.data['requirements']:
                if requirement['old_id']!=source:
                    self.assertNotIn(unit['id'],requirement['implementation']['related_unit_ids'])
        # Q005 shares D02 but has no direct implemented source; domain membership is not evidence.
        self.assertEqual(requirements['Q005']['target_domain'],'D02')
        self.assertEqual(requirements['Q005']['implementation']['related_unit_ids'],[])
        self.assertEqual(requirements['Q005']['implementation']['source_scope'],'unimplemented')
        for unit in self.data['units']:
            self.assertFalse(unit['full_scope_completed'])
            for requirement in self.data['requirements']:
                self.assertEqual(unit['id'] in requirement['implementation']['related_unit_ids'],
                                 requirement['old_id'] in unit['source_requirement_ids'])

    def test_invalid_source_mapping_fails_instead_of_implying_domain_coverage(self):
        from copy import deepcopy
        for source in [[],['Q999'],['Q002','Q002'],['Q022']]:
            units=deepcopy(catalog.UNITS)
            next(u for u in units if u.get('unit_key')=='minutes')['source_requirement_ids']=source
            with self.subTest(source=source),patch.object(catalog,'UNITS',units):
                with self.assertRaises(ValueError):catalog.build_catalog()

    def test_new_projects_refer_only_to_their_explicit_partial_scope(self):
        projects={unit.get('project_key'):unit for unit in self.data['units'] if unit['course']=='projects'}
        expected={
            'shift-quality-lab':(['S03','S05','S12'],['Q009','Q010','Q011','Q033','Q034','Q037']),
            'shift-allocation-pg':(['S13','S17','S18','S19'],['Q035','Q042','Q043','Q044','Q046']),
            'roster-optimizer':(['S37'],['Q101','Q102','Q103']),
        }
        for key,(stages,requirements) in expected.items():
            unit=projects[key]
            self.assertEqual(unit['href'],f'/projects?project={key}')
            self.assertEqual(unit['stage_ids'],stages)
            self.assertEqual(unit['source_requirement_ids'],requirements)
            self.assertEqual(unit['source_scope'],'partial')
            self.assertFalse(unit['full_scope_completed'])
        # Adding a real PostgreSQL project does not rewrite the SQLite project's capability.
        self.assertEqual(projects['support-ticket-api']['source_requirement_ids'],['Q041','Q043','Q094'])
        self.assertNotIn('S13',projects['support-ticket-api']['stage_ids'])
        self.assertFalse(any('Q104' in unit['source_requirement_ids'] for unit in projects.values()))

    def test_rules_navigation_resolves_to_actual_task_definitions(self):
        import rules_tasks
        definitions={task['id']:task for task in rules_tasks.list_tasks()}
        mapped=set()
        for unit in self.data['units']:
            if unit['course']!='rules':continue
            for variant in unit['task_variants']:
                self.assertIn(variant['id'],definitions)
                task=definitions[variant['id']]
                self.assertEqual(task['unit_id'],unit['unit_key'])
                self.assertEqual(task['kind'],variant['kind'])
                self.assertEqual(task['source_ids'],unit['source_requirement_ids'])
                mapped.add(task['id'])
        self.assertEqual(mapped,set(definitions))

    def test_read_only_projection_does_not_change_source_or_share_mutable_state(self):
        before=catalog.PLAN_PATH.read_bytes()
        first=catalog.build_catalog()
        first['units'][0]['stage_ids'].append('S47')
        first['requirements'][0]['must_preserve']['real_deliverables'].clear()
        second=catalog.build_catalog()
        self.assertNotIn('S47',second['units'][0]['stage_ids'])
        self.assertTrue(second['requirements'][0]['must_preserve']['real_deliverables'])
        self.assertEqual(catalog.PLAN_PATH.read_bytes(),before)

    def test_route_choice_adds_only_its_s43_branch(self):
        nodes=self.original['capability_stage_nodes']
        wanted={'software':{'S19','S20','S24'},'data':{'S28'},'predictive_ai':{'S32'},'retrieval_generative_ai':{'S36'},'optimisation':{'S38'}}
        for route,parents in wanted.items():
            closure=catalog.dependency_closure(nodes,'S43',route)
            selected={e['requires_id'] for e in closure['edges'] if e['stage_id']=='S43' and e['reason']!='共同前置'}
            self.assertEqual(selected,parents)
        common=catalog.dependency_closure(nodes,'S43')
        self.assertFalse(any(e['stage_id']=='S43' and e['reason']!='共同前置' for e in common['edges']))
        with self.assertRaises(ValueError):catalog.dependency_closure(nodes,'S43',conditions={'S43':['software','data']})

    def test_optional_prerequisites_stay_optional_and_order_is_valid(self):
        nodes=self.original['capability_stage_nodes']
        self.assertEqual(catalog.dependency_closure(nodes,'S08')['stage_ids'],['S01','S08'])
        advanced=catalog.dependency_closure(nodes,'S08',conditions={'S08':['advanced_time_reporting']})
        self.assertIn('S07',advanced['stage_ids'])
        self.assertNotIn('S05',advanced['stage_ids'])
        self.assertEqual(catalog.dependency_closure(nodes,'S21')['stage_ids'],['S01','S21'])
        built=catalog.dependency_closure(nodes,'S21',conditions={'S21':['self_built_api']})
        self.assertIn('S16',built['stage_ids'])
        self.assertNotIn('S35',catalog.dependency_closure(nodes,'S40')['stage_ids'])
        real=catalog.dependency_closure(nodes,'S40',conditions={'S40':['real_model']})
        self.assertIn('S35',real['stage_ids'])
        for closure in [advanced,built,real]:
            order=closure['stage_ids']
            self.assertEqual(len(order),len(set(order)))
            self.assertTrue(all(order.index(e['requires_id'])<order.index(e['stage_id']) for e in closure['edges']))
        self.assertNotIn('S09',catalog.dependency_closure(nodes,'S38')['stage_ids'])
        self.assertIn('S09',catalog.dependency_closure(nodes,'S47','optimisation')['stage_ids'])

    def test_malformed_dependency_is_reported_instead_of_omitted(self):
        with self.assertRaises(ValueError):catalog.dependency_closure([{'id':'A','requires':['A']}],'A')
        with self.assertRaises(ValueError):catalog.dependency_closure([{'id':'A','requires':['B']}],'A')
        with self.assertRaises(ValueError):catalog.dependency_closure(self.data['stages'],'S06',route='all')
        with self.assertRaises(ValueError):catalog.dependency_closure(self.data['stages'],'S08',conditions={'S08':['nonsense']})

    @unittest.skipUnless(shutil.which('node'),'Node is required for actual frontend logic checks')
    def test_actual_frontend_filter_and_closure_preserve_routes_and_exact_ids(self):
        source=Path(catalog.__file__).parent/'web'/'catalog.js'
        js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const input=JSON.parse(fs.readFileSync(0,'utf8'));const context={};vm.createContext(context);
vm.runInContext(fs.readFileSync(input.source,'utf8'),context);const api=context.CareerGymCatalog,data=input.data;
assert.equal(api.filterItems(data,'requirements',{query:'Q031'}).length,1);
assert.equal(api.filterItems(data,'stages',{query:'s06'})[0].id,'S06');
assert.equal(api.filterItems(data,'domains',{query:'D24'})[0].id,'D24');
assert.equal(api.filterItems(data,'requirements',{}).length,120);
const domains=api.filterItems(data,'domains',{route:'optimisation',includeConditional:false}).map(x=>x.id);
assert(domains.includes('D22'));assert(!domains.includes('D24'));assert(!domains.includes('D18'));
const optional=api.filterItems(data,'domains',{route:'optimisation',includeConditional:true}).map(x=>x.id);
assert(optional.includes('D24'));assert(optional.includes('D18'));
assert.equal(api.filterItems(data,'requirements',{query:'\"<script>'}).length,0);
assert.deepEqual(Array.from(api.dependencyClosure(data.stages,'S08').stage_ids),['S01','S08']);
assert(!api.dependencyClosure(data.stages,'S40').stage_ids.includes('S35'));
assert(api.dependencyClosure(data.stages,'S40','',{'S40':['real_model']}).stage_ids.includes('S35'));
for(const route of data.routes){
 const actual=api.dependencyClosure(data.stages,'S47',route.id).stage_ids;
 assert.deepEqual(Array.from(actual),route.delivery_closure.stage_ids);
}
console.log('Actual catalog filter and branch logic passed');
"""
        result=subprocess.run(['node','-e',js],input=json.dumps({'source':str(source),'data':self.data}),text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__=='__main__':unittest.main()
