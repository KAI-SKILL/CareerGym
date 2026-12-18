"""Run from the project directory: python -m delivery_risk --help."""
import argparse
import json
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description="Synthetic delivery-risk experiment; no production claim")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect", help="validate data, feature timing and chronological splits")
    inspect.add_argument("--data", required=True)
    train = sub.add_parser("train", help="fit on train, tune on validation, evaluate frozen holdout")
    train.add_argument("--data", required=True); train.add_argument("--out", required=True)
    predict = sub.add_parser("predict", help="score using a trusted model from your own training run")
    predict.add_argument("--model", required=True); predict.add_argument("--input", required=True); predict.add_argument("--output", required=True)
    verify = sub.add_parser("verify", help="verify generated artifact hashes without loading the model")
    verify.add_argument("--artifacts", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            from .data import inspect_data
            result = inspect_data(args.data)
        else:
            from .workflow import train, predict, verify
            if args.command == "train": result = train(args.data, args.out)
            elif args.command == "predict": result = predict(args.model, args.input, args.output)
            else: result = verify(args.artifacts)
    except (ValueError, OSError, KeyError, ImportError) as exc:
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
