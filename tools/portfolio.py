"""Run from the CareerGym root or by the relative path shown in a project guide."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from portfolio_core import main

if __name__ == '__main__':
    raise SystemExit(main())
