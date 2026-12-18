"""Fault-injection checks for declared authoring contracts, not lesson quality."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.check_course_contracts import SOURCE_MAP, validate_contracts


ROOT = Path(__file__).resolve().parents[1]


class CourseContractChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads((ROOT / "course_contracts.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.document = copy.deepcopy(self.original)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        # The checker only inspects file existence. Do not execute lesson files.
        paths = {p for c in self.document["courses"] for p in c["implementation_files"]}
        paths.update(p for c in self.document["courses"] for a in c["activities"] for p in a["materials"])
        for path in paths:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fixture only; never executed", encoding="utf-8")
        source = self.root / SOURCE_MAP
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes((ROOT / SOURCE_MAP).read_bytes())

    def course(self, index=0):
        return self.document["courses"][index]

    def activity(self, course=0, index=1):
        return self.course(course)["activities"][index]

    def reject(self, code):
        report = validate_contracts(self.document, self.root)
        self.assertFalse(report["ok"], report)
        self.assertIn(code, {item["code"] for item in report["errors"]}, report)
        return report

    def test_real_package_preserves_old_workflows_rules_and_project_units(self):
        report = validate_contracts(self.original, ROOT)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(13, report["course_count"])
        self.assertEqual({"PY-P01", "SQL-P01", "DOCKER-P01", "GIT-P01", "Q002", "Q003", "Q004",
                          "PROJECT-OPS-DATA", "PROJECT-TICKET-API", "PROJECT-DELIVERY-ML",
                          "PROJECT-SHIFT-QUALITY", "PROJECT-SHIFT-PG", "PROJECT-ROSTER-OPT"},
                         {c["id"] for c in report["courses"]})
        self.assertEqual({"python_files", "sql_queries", "docker_services", "git_repository", "rule_functions",
                          "terminal_project"},
                         {c["work_mode"] for c in report["courses"]})
        self.assertEqual({"PY-P01": 4, "SQL-P01": 6, "DOCKER-P01": 7, "GIT-P01": 8,
                          "Q002": 7, "Q003": 7, "Q004": 8, "PROJECT-OPS-DATA": 12,
                          "PROJECT-TICKET-API": 14, "PROJECT-DELIVERY-ML": 13,
                          "PROJECT-SHIFT-QUALITY": 20, "PROJECT-SHIFT-PG": 17,
                          "PROJECT-ROSTER-OPT": 17},
                         {c["id"]: c["activities"] for c in report["courses"]})
        self.assertTrue(report["still_required"])

    def test_activity_count_is_not_a_fixed_template(self):
        extra = copy.deepcopy(self.activity(index=3))
        extra.update(id="additional-reflection", depends_on=["explain"])
        self.course()["activities"].append(extra)
        report = validate_contracts(self.document, self.root)
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(5, report["courses"][0]["activities"])

    def test_first_ten_course_contracts_keep_their_original_semantics(self):
        encoded=json.dumps(self.original['courses'][:10],sort_keys=True,ensure_ascii=False).encode('utf-8')
        self.assertEqual(hashlib.sha256(encoded).hexdigest(),
                         '4e99861c881d87af253a81768828646a57902be2a5ac630e4d2a3466f5e590c9')

    def test_project_activities_resolve_to_real_handbook_phases(self):
        for course in self.original['courses']:
            if course['work_mode']!='terminal_project':continue
            handbooks=[path for path in course['implementation_files'] if path.endswith('/handbook.json')]
            self.assertEqual(len(handbooks),1,course['id'])
            handbook=json.loads((ROOT/handbooks[0]).read_text(encoding='utf-8'))
            actual={activity['handbook_phase'] for activity in course['activities']}
            self.assertEqual(actual,{phase['id'] for phase in handbook['phases']},course['id'])
            # Delivery automation must not turn the independent assignment into a reference answer.
            self.assertIs(handbook['independent_change']['answer_provided'],False)
            independent=[activity for activity in course['activities']
                         if activity['verification'].get('review_status')=='pending_human_review']
            self.assertTrue(independent,course['id'])
            for activity in independent:
                self.assertEqual(activity['tool'],'human_review')
                self.assertEqual(activity['verification']['method'],'human_rubric')
                self.assertIs(activity['verification']['automatic_mastery'],False)

    def test_new_project_contracts_and_catalog_agree_on_partial_sources(self):
        import catalog
        units={unit['id']:unit for unit in catalog.build_catalog()['units']}
        expected={'PROJECT-SHIFT-QUALITY','PROJECT-SHIFT-PG','PROJECT-ROSTER-OPT'}
        courses={course['id']:course for course in self.original['courses'] if course['id'] in expected}
        self.assertEqual(set(courses),expected)
        for identifier,course in courses.items():
            self.assertEqual(course['stage_refs'],units[identifier]['stage_ids'])
            self.assertEqual(course['requirement_refs'],units[identifier]['source_requirement_ids'])
            self.assertEqual(course['source_scope'],'partial')
            self.assertTrue(course['provider_supplied'])

    def test_missing_real_material_file_rejected(self):
        (self.root / "lesson.py").unlink()
        self.reject("missing_file")

    def test_executor_must_match_workflow(self):
        self.activity()["tool"] = "sqlite_execution"
        self.reject("tool_work_mode")

    def test_execution_cannot_use_argument_as_artifact(self):
        self.activity()["evidence_form"] = "argument"
        self.reject("tool_evidence")

    def test_unregistered_tool_rejected(self):
        self.activity()["tool"] = "imaginary_cloud_runner"
        self.reject("unknown_tool")

    def test_missing_executor_implementation_rejected(self):
        self.course()["implementation_files"].remove("runner.py")
        self.reject("missing_tool_implementation")

    def test_missing_activity_prerequisite_rejected(self):
        self.activity()["depends_on"] = ["not-created"]
        self.reject("missing_dependency")

    def test_cycle_including_first_activity_rejected(self):
        self.activity(index=0)["depends_on"] = ["explain"]
        self.reject("dependency_cycle")

    def test_duplicate_activity_identifier_rejected(self):
        self.activity()["id"] = self.activity(index=0)["id"]
        self.reject("duplicate_id")

    def test_missing_declared_stage_prerequisite_rejected(self):
        self.course(1)["entry_stage_refs"] = []
        self.reject("missing_stage_prerequisite")

    def test_unknown_source_stage_rejected(self):
        self.course()["stage_refs"].append("S999")
        self.reject("unknown_stage")

    def test_unknown_original_requirement_rejected(self):
        self.course()["requirement_refs"].append("Q999")
        self.reject("unknown_requirement")

    def test_requirement_from_other_domain_rejected(self):
        self.course()["requirement_refs"].append("Q053")
        self.reject("source_domain_mismatch")

    def test_open_task_cannot_claim_single_answer(self):
        self.activity(index=0)["verification"]["unique_answer"] = True
        self.reject("open_task_policy")

    def test_open_task_requires_quality_criteria(self):
        self.activity(index=0)["verification"]["quality_criteria"] = []
        self.reject("open_task_policy")

    def test_open_task_cannot_be_automatically_graded_as_mastery(self):
        self.activity(index=0)["verification"]["automatic_mastery"] = True
        self.reject("mastery_claim")

    def test_empty_acceptance_rejected(self):
        self.activity()["verification"]["criteria"] = []
        self.reject("empty_acceptance")

    def test_acceptance_needs_expected_result_not_only_observable(self):
        self.activity()["verification"]["criteria"][0]["expected"] = "  "
        self.reject("required_text")

    def test_convergent_practice_cannot_be_replaced_with_nonempty_explanation(self):
        activity = self.activity()
        activity.update(tool="human_review", evidence_form="argument")
        activity["verification"].update(method="human_rubric", quality_criteria=["解释非空"], reviewer="观察者")
        self.reject("practice_requires_execution")

    def test_nonempty_text_is_not_an_acceptance_method(self):
        self.activity()["verification"]["method"] = "nonempty_text"
        self.reject("verification_method")

    def test_provider_demo_cannot_be_counted_as_learner_execution(self):
        self.activity(course=3, index=5)["activity_kind"] = "practice"
        self.reject("demo_attribution")

    def test_material_paths_must_stay_in_package(self):
        for path in ("../outside.txt", "/etc/passwd", "C:\\outside.txt"):
            with self.subTest(path=path):
                self.activity()["materials"] = [path]
                self.reject("outside_package")

    def test_symlink_cannot_escape_package(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "material.txt"
            target.write_text("outside", encoding="utf-8")
            link = self.root / "escape.txt"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink unavailable on this host")
            self.activity()["materials"] = ["escape.txt"]
            self.reject("outside_package")

    def test_malformed_container_reports_failure(self):
        for document in (None, [], {"schema_version": 1, "source_map": SOURCE_MAP, "courses": [None]}):
            with self.subTest(document=document):
                self.assertFalse(validate_contracts(document, self.root)["ok"])

    def test_malformed_work_mode_reports_failure_without_crashing(self):
        self.course()["work_mode"] = ["python_files"]
        self.reject("unknown_work_mode")

    def test_boolean_is_not_a_schema_version(self):
        self.document["schema_version"] = True
        self.reject("schema_version")

    def test_missing_recovery_rejected(self):
        self.activity()["recovery"] = ""
        self.reject("required_text")

    def test_cli_uses_own_package_root_from_another_directory(self):
        process = subprocess.run([sys.executable, str(ROOT / "tools/check_course_contracts.py"), "--json"],
                                 cwd=self.root, text=True, encoding="utf-8", capture_output=True, timeout=15)
        self.assertEqual(0, process.returncode, process.stderr or process.stdout)
        report = json.loads(process.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual("structure_resources_tool_contracts_only", report["scope"])
        self.assertEqual(13, report["course_count"])


if __name__ == "__main__":
    unittest.main()
