"""Read-only author checks. No model, course execution or learner grading."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import sys


SOURCE_MAP = "docs/full_plan/capability_map.json"
# Explicit adapters, not capabilities inferred from a filename or prose.
TOOLS = {
    "python_execution": ("python_files", ("runner.py", "worker.py")),
    "sqlite_execution": ("sql_queries", ("sql_executor.py", "sql_engine.py")),
    "docker_execution": ("docker_services", ("docker_runner.py", "docker_engine.py")),
    "git_execution": ("git_repository", ("git_engine.py",)),
    "rules_execution": ("rule_functions", ("rules_worker.py", "rules_tasks.py", "rules_engine.py")),
    "portfolio_execution": ("terminal_project", ("portfolio_core.py", "tools/portfolio.py")),
    "human_review": (None, ()),
}
PENDING = [
    "原要求独立审查：任务标签、验收含义、范围保真、语义缩水和答案泄露没有自动判定。",
    "运行验证：文件存在不证明工具可用；Docker服务端、Git、Windows等目标环境须实际运行。",
    "人工与真人验证：开放任务按质量标准人工评阅；理解、独立迁移和延迟保持须另行观察。",
]


def validate_contracts(document, root):
    """Return structured findings; only inspect package files, never execute them."""
    root = Path(root).resolve()
    errors, summaries = [], []

    def error(code, location, message):
        errors.append({"code": code, "location": location, "message": message})

    def text(value, location):
        if not isinstance(value, str) or not value.strip():
            error("required_text", location, "需要非空说明；存在说明不代表其语义正确。")
            return False
        return True

    def strings(value, location, allow_empty=False):
        if not isinstance(value, list) or (not value and not allow_empty):
            error("required_list", location, "需要明确的列表。")
            return []
        result = []
        for i, item in enumerate(value):
            if text(item, f"{location}[{i}]"):
                if item in result:
                    error("duplicate_reference", location, item)
                result.append(item)
        return result

    def package_file(value, location):
        if not text(value, location):
            return False
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
            error("outside_package", location, "文件必须使用包内相对路径。")
            return False
        try:
            resolved = (root / value).resolve()
            if not resolved.is_relative_to(root):
                error("outside_package", location, "符号链接不能指向包外。")
                return False
            if not resolved.is_file():
                error("missing_file", location, value)
                return False
        except (OSError, RuntimeError, ValueError):
            error("invalid_path", location, "无法解析文件路径。")
            return False
        return True

    def result():
        return {"ok": not errors, "scope": "structure_resources_tool_contracts_only",
                "course_count": len(summaries), "courses": summaries,
                "errors": errors, "still_required": PENDING[:]}

    if not isinstance(document, dict):
        error("invalid_document", "$", "契约根节点必须为对象。")
        return result()
    if type(document.get("schema_version")) is not int or document.get("schema_version") != 1:
        error("schema_version", "schema_version", "仅支持版本1。")
    if document.get("source_map") != SOURCE_MAP:
        error("source_map", "source_map", "必须引用包内原始能力图。")
    if not package_file(SOURCE_MAP, "source_map"):
        return result()
    try:
        source = json.loads((root / SOURCE_MAP).read_text(encoding="utf-8"))
        stages = {item["id"]: item for item in source["capability_stage_nodes"]}
        questions = {item["old_id"]: item for item in source["coverage_rows"]}
    except (OSError, ValueError, KeyError, TypeError):
        error("invalid_source_map", "source_map", "无法读取能力阶段和原要求索引。")
        return result()
    courses = document.get("courses")
    if not isinstance(courses, list) or not courses:
        error("required_courses", "courses", "至少登记一个课程契约。")
        return result()
    course_ids = set()
    for ci, course in enumerate(courses):
        loc = f"courses[{ci}]"
        if not isinstance(course, dict):
            error("invalid_course", loc, "课程必须为对象。")
            continue
        course_id = course.get("id")
        if not isinstance(course_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", course_id):
            error("invalid_id", loc + ".id", "课程ID须为字母、数字、横线或下划线。")
        elif course_id in course_ids:
            error("duplicate_id", loc + ".id", course_id)
        else:
            course_ids.add(course_id)
        for key in ("title", "goal", "scope_note"):
            text(course.get(key), loc + "." + key)
        strings(course.get("provider_supplied"), loc + ".provider_supplied")
        if course.get("source_scope") != "partial":
            error("source_scope", loc, "局部单元不能由契约检查标记整项原要求完成。")
        mode = course.get("work_mode")
        if not isinstance(mode, str) or mode not in {value[0] for value in TOOLS.values() if value[0]}:
            error("unknown_work_mode", loc + ".work_mode", str(mode))
        refs = strings(course.get("stage_refs"), loc + ".stage_refs")
        entries = strings(course.get("entry_stage_refs"), loc + ".entry_stage_refs", True)
        qrefs = strings(course.get("requirement_refs"), loc + ".requirement_refs")
        for ref in refs + entries:
            if ref not in stages:
                error("unknown_stage", loc, ref)
        for ref in qrefs:
            if ref not in questions:
                error("unknown_requirement", loc, ref)
        available = set(refs + entries)
        for ref in refs:
            for dependency in stages.get(ref, {}).get("requires", []):
                if dependency not in available:
                    error("missing_stage_prerequisite", loc, f"{ref}需要{dependency}；登记入口或本课承担。")
        domains = {d for ref in refs for d in stages.get(ref, {}).get("domains", [])}
        for ref in qrefs:
            if ref in questions and questions[ref].get("target_domain") not in domains:
                error("source_domain_mismatch", loc, ref)
        implementation = strings(course.get("implementation_files"), loc + ".implementation_files")
        for path in implementation:
            package_file(path, loc + ".implementation_files")
        activities = course.get("activities")
        if not isinstance(activities, list) or not activities:
            error("required_activities", loc, "需要实际活动列表。")
            continue
        ids, graph, practices = set(), {}, 0
        for ai, activity in enumerate(activities):
            aloc = f"{loc}.activities[{ai}]"
            if not isinstance(activity, dict):
                error("invalid_activity", aloc, "活动必须为对象。")
                continue
            aid = activity.get("id")
            valid_id = isinstance(aid, str) and re.fullmatch(r"[a-z0-9_-]+", aid)
            if not valid_id:
                error("invalid_id", aloc, "活动ID须为小写字母、数字、横线或下划线。")
            elif aid in ids:
                error("duplicate_id", aloc, aid)
            else:
                ids.add(aid)
            for key in ("goal", "learner_activity", "recovery"):
                text(activity.get(key), aloc + "." + key)
            for ref in strings(activity.get("requirement_refs"), aloc + ".requirement_refs"):
                if ref not in qrefs:
                    error("activity_requirement", aloc, f"{ref}未在课程来源中登记。")
            dependencies = strings(activity.get("depends_on"), aloc + ".depends_on", True)
            if valid_id:
                graph[aid] = dependencies
            for path in strings(activity.get("materials"), aloc + ".materials"):
                package_file(path, aloc + ".materials")
            kind, evidence = activity.get("task_nature"), activity.get("evidence_form")
            if kind not in ("convergent", "gradable_open", "reflective"):
                error("task_nature", aloc, "未知任务性质。")
            if evidence not in ("artifact", "argument", "performance"):
                error("evidence_form", aloc, "未知证据形态。")
            role = activity.get("activity_kind")
            if role not in ("practice", "analysis", "reflection", "provider_demo"):
                error("activity_kind", aloc, "未知活动类型。")
            practices += role == "practice"
            tool = activity.get("tool")
            tool_info = TOOLS.get(tool) if isinstance(tool, str) else None
            if tool_info is None:
                error("unknown_tool", aloc, "执行器/人工评阅方式未登记。")
            else:
                tool_mode, required_files = tool_info
                if tool_mode is not None and tool_mode != mode:
                    error("tool_work_mode", aloc, "执行器与真实工作方式不匹配。")
                if tool_mode is not None and evidence not in ("artifact", "performance"):
                    error("tool_evidence", aloc, "执行器不能用论述文本替代实作证据。")
                for path in required_files:
                    if path not in implementation:
                        error("missing_tool_implementation", aloc, path)
            verification = activity.get("verification")
            if not isinstance(verification, dict):
                error("missing_verification", aloc, "需要验收合同。")
                continue
            method = verification.get("method")
            if method not in ("execution", "human_rubric", "provider_observation"):
                error("verification_method", aloc, "非空文本等占位条件不能作为验收方法。")
            criteria = verification.get("criteria")
            if not isinstance(criteria, list) or not criteria:
                error("empty_acceptance", aloc, "至少有一个观察项和期望结果。")
            else:
                for criterion in criteria:
                    if not isinstance(criterion, dict):
                        error("invalid_criterion", aloc, "验收项必须包括observable和expected。")
                    else:
                        text(criterion.get("observable"), aloc + ".observable")
                        text(criterion.get("expected"), aloc + ".expected")
            quality = strings(verification.get("quality_criteria"), aloc + ".quality_criteria", True)
            if type(verification.get("unique_answer")) is not bool:
                error("answer_policy", aloc, "显式声明是否存在唯一答案。")
            if verification.get("automatic_mastery") is not False:
                error("mastery_claim", aloc, "该工具不自动判定学习掌握。")
            if method == "human_rubric":
                if tool != "human_review" or not quality:
                    error("human_review_contract", aloc, "人工评阅需要人工方式和质量标准。")
                text(verification.get("reviewer"), aloc + ".reviewer")
            elif tool == "human_review":
                error("tool_method", aloc, "人工评阅不能冒充执行结果。")
            if kind in ("gradable_open", "reflective") and (
                method != "human_rubric" or not quality or verification.get("unique_answer") is not False
            ):
                error("open_task_policy", aloc, "开放任务需要质量标准、人工评阅和非唯一答案。")
            if role == "practice" and kind == "convergent" and (
                method != "execution" or tool == "human_review" or evidence not in ("artifact", "performance")
            ):
                error("practice_requires_execution", aloc, "可判对错的实作必须核对实际产物/运行表现。")
            if (role == "provider_demo") != (method == "provider_observation"):
                error("demo_attribution", aloc, "提供者演示必须单独归属，不能作为学员独立执行。")
        for aid, dependencies in graph.items():
            for dependency in dependencies:
                if dependency not in ids:
                    error("missing_dependency", loc + "." + aid, dependency)
        # Kahn traversal, including disconnected branches, avoids recursion limits.
        remaining = {aid: {d for d in deps if d in ids} for aid, deps in graph.items()}
        while remaining:
            ready = {aid for aid, deps in remaining.items() if not deps}
            if not ready:
                error("dependency_cycle", loc, ", ".join(sorted(remaining)))
                break
            remaining = {aid: deps - ready for aid, deps in remaining.items() if aid not in ready}
        if not practices:
            error("missing_practice", loc, "不能仅登记提供者演示或说明。")
        summaries.append({"id": course_id, "work_mode": mode, "activities": len(activities)})
    return result()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="输出完整结构化报告")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        document = json.loads((root / "course_contracts.json").read_text(encoding="utf-8"))
        report = validate_contracts(document, root)
    except (OSError, ValueError) as exc:
        report = {"ok": False, "courses": [], "errors": [{"code": "load_failed", "message": str(exc)}],
                  "still_required": PENDING[:]}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("作者结构预检：" + ("通过" if report["ok"] else "未通过"))
        for course in report["courses"]:
            print(f"  {course['id']}: {course['work_mode']}, {course['activities']}项活动")
        for item in report["errors"]:
            print(f"  [{item['code']}] {item.get('location', '')}: {item['message']}")
        print("本次仅检查引用、文件、依赖与工具/证据合同。")
        for item in report["still_required"]:
            print("待另行检查：" + item)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
