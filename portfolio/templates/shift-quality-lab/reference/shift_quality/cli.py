"""CSV CLI adapter. Stdout contains business JSON only; diagnostics go to stderr."""
import argparse
import sys
from pathlib import Path
from .parser import InputError, read_csv
from .report import atomic_write_json, build_report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Quality report for synthetic actual shifts")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true", help="explicitly replace an existing report")
    args = parser.parse_args(argv)
    try:
        if args.input.resolve() == args.output.resolve():
            raise InputError("INPUT_OUTPUT_CONFLICT: never overwrite source input")
        if args.output.exists() and args.input.exists() and args.output.samefile(args.input):
            raise InputError("INPUT_OUTPUT_CONFLICT: hard-linked input cannot be an output")
        result = build_report(read_csv(args.input))
        text = atomic_write_json(args.output, result, args.overwrite)
    except (InputError, OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(text)
    print(f"accepted={result['summary']['accepted_count']} rejected={result['summary']['rejected_count']}",
          file=sys.stderr)
    return 0
