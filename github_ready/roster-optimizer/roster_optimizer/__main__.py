import argparse
import json
import sys
from .contract import ContractError, load_problem, read_json
from .checker import verify
from .solvers import greedy, enumerate_micro, solve_cp_sat
from .report import write_json, benchmark, distinct_output


def main(argv=None):
    parser = argparse.ArgumentParser(description="Strict synthetic roster-v1 engineering CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    solve = commands.add_parser("solve")
    solve.add_argument("--input", required=True)
    solve.add_argument("--method", choices=["greedy", "enumerate", "cp-sat"], default="cp-sat")
    solve.add_argument("--output", required=True)
    solve.add_argument("--time-limit", type=float, default=10)
    solve.add_argument("--seed", type=int, default=17)
    check = commands.add_parser("verify")
    check.add_argument("--input", required=True)
    check.add_argument("--solution", required=True)
    check.add_argument("--output", required=True)
    bench = commands.add_parser("benchmark")
    bench.add_argument("--data", default="data")
    bench.add_argument("--output-dir", default="artifacts/benchmark")
    args = parser.parse_args(argv)
    try:
        if args.command == "solve":
            distinct_output(args.output, args.input)
            problem = load_problem(args.input)
            result = solve_cp_sat(problem, args.time_limit, args.seed) if args.method == "cp-sat" else (greedy(problem) if args.method == "greedy" else enumerate_micro(problem))
            write_json(args.output, result)
            print(json.dumps({"status": result["status"], "cost": result["cost"], "output": args.output}))
            return 0
        if args.command == "verify":
            distinct_output(args.output, args.input, args.solution)
            result = verify(load_problem(args.input), read_json(args.solution))
            write_json(args.output, result)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result["valid"] else 1
        result = benchmark(args.data, args.output_dir)
        print(json.dumps({"runs": len(result["results"]), "optimal_comparisons": len(result["optimal_cost_comparisons"]), "output_dir": args.output_dir}))
        return 0
    except (ContractError, OSError) as exc:
        print(f"input/output error: {exc}", file=sys.stderr)
        return 2
    except ImportError as exc:
        print(f"dependency unavailable: {exc}; install requirements.txt in this project's venv", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
