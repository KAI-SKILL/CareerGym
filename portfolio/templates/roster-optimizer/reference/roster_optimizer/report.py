"""Measured benchmark evidence, HTML, and input/code provenance."""
from datetime import datetime, timezone
from hashlib import sha256
import html
import json
import os
from pathlib import Path
import platform
import tempfile
from .contract import ContractError, load_problem
from .solvers import greedy, enumerate_micro, solve_cp_sat


def output_path(path):
    path = Path(path)
    resolved = path.resolve()
    allowed = [(Path.cwd() / name).resolve() for name in ("artifacts", "evidence", "runtime")]
    if not any(resolved != base and resolved.is_relative_to(base) for base in allowed):
        raise ContractError("outputs must be inside this project's artifacts/, evidence/, or runtime/")
    return path


def distinct_output(path, *sources):
    """Reject overwrite of any consumed input, including symlink/hard-link aliases."""
    destination = output_path(path)
    for source in sources:
        original = Path(source)
        if destination.resolve() == original.resolve() or (destination.exists() and original.exists() and destination.samefile(original)):
            raise ContractError("output must be distinct from input and solution files")
    return destination


def write_text(path, text):
    path = output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".writing-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def benchmark(data_directory="data", output_directory="artifacts/benchmark"):
    source = Path(data_directory)
    output = Path(output_directory)
    output_path(output / "latest.json")
    names = ["tiny", "greedy_trap", "empty", "infeasible", "enum_limit", "week"]
    rows, lineage = [], []
    for name in names:
        path = source / f"{name}.json"
        problem = load_problem(path)
        lineage.append({"case": name, "path": path.as_posix(), "sha256": sha256(path.read_bytes()).hexdigest(), "employees": len(problem["employees"]), "slots": len(problem["slots"]), "synthetic": True})
        for operation in (greedy, enumerate_micro, solve_cp_sat):
            result = operation(problem)
            result["case"] = name
            total = len(problem["slots"])
            check = result["verification"]
            result["coverage_ratio"] = (check["covered_slots"] / total if total else 1.0) if check else None
            result["violation_count"] = len(check["violations"]) if check else None
            rows.append(result)
    # A real zero-budget call, recorded as returned; never substitute a desired status.
    budget = solve_cp_sat(load_problem(source / "week.json"), time_limit=0)
    budget["case"] = "week_zero_budget"
    budget["coverage_ratio"] = None if budget["verification"] is None else budget["verification"]["covered_slots"] / 21
    budget["violation_count"] = None if budget["verification"] is None else len(budget["verification"]["violations"])
    rows.append(budget)
    by_key = {(row["case"], row["method"]): row for row in rows}
    comparisons = []
    for name in names:
        cp, exhaustive = by_key[name, "cp-sat"], by_key[name, "enumerate"]
        if cp["status"] == exhaustive["status"] == "optimal":
            equal = cp["cost"] == exhaustive["cost"] and cp["verification"]["valid"] and exhaustive["verification"]["valid"]
            comparisons.append({"case": name, "criterion": "independent legality and optimum cost, not identical assignments", "passed": equal, "cost": cp["cost"]})
            if not equal:
                raise RuntimeError(f"independent optimal-cost disagreement for {name}")
    code = [{"path": p.as_posix(), "sha256": sha256(p.read_bytes()).hexdigest()} for p in sorted(Path("roster_optimizer").glob("*.py"))]
    report = {"schema_version": 1, "generated_at_utc": datetime.now(timezone.utc).isoformat(), "python_version": platform.python_version(), "platform": platform.platform(),
              "scope": "synthetic training fixtures only; no actual staff, business savings, labor-law compliance, or performance SLA", "executed_here": True,
              "results": rows, "optimal_cost_comparisons": comparisons, "input_lineage": lineage, "code_lineage": code,
              "ci_status": "configuration supplied; remote GitHub Actions status is not established by this report"}
    write_json(output / "latest.json", report)
    def cell(value):
        return html.escape("—" if value is None else str(value))
    body = "".join("<tr>" + "".join(f"<td>{cell(row.get(k))}</td>" for k in ["case", "method", "status", "cost", "coverage_ratio", "violation_count", "elapsed_seconds"]) + "</tr>" for row in rows)
    doc = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Measured roster benchmark</title>
<style>body{{font:16px system-ui;max-width:1200px;margin:40px auto;padding:0 20px;color:#162b3b}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border:1px solid #c9d5de;padding:9px;text-align:left}}th{{background:#163f4c;color:white}}tr:nth-child(even){{background:#edf4f6}}code{{overflow-wrap:anywhere}}.wrap{{overflow-x:auto}}</style>
<h1>Roster engineering: measured evidence</h1><p>{html.escape(report['scope'])}</p><p>Generated {html.escape(report['generated_at_utc'])}; Python {report['python_version']}. Costs: synthetic integer points. No optimal claim for greedy.</p>
<div class="wrap"><table><thead><tr><th>Case</th><th>Method</th><th>Status</th><th>Cost</th><th>Coverage</th><th>Violations</th><th>Elapsed seconds</th></tr></thead><tbody>{body}</tbody></table></div>
<h2>Interpretation / 解释</h2><p>partial means a greedy prefix failed. not_solved means the exhaustive-search limit prevented a decision. unknown means CP-SAT did not prove a result under its recorded budget. infeasible is reported only by a complete proof. A dash means no candidate was available to check.</p>
<p>同成本解只比较独立合法性和目标值，不要求分配字典相同。{len(comparisons)} micro comparisons passed. Actual elapsed times are single-run observations, not performance guarantees.</p>
<h2>Data lineage</h2><ul>{''.join('<li>'+html.escape(x['case'])+': <code>'+x['sha256']+'</code></li>' for x in lineage)}</ul>
<p>Full results, assignments, solver version, parameters, code fingerprints and checks: <a href="latest.json">latest.json</a>.</p><p>{html.escape(report['ci_status'])}</p></html>'''
    write_text(output / "index.html", doc)
    return report
