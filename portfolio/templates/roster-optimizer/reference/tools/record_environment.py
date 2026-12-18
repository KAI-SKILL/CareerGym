from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import platform
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roster_optimizer.report import write_json


if __name__ == "__main__":
    result = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(), "platform": platform.platform(), "packages": {name: version(name) for name in ("ortools", "numpy", "pandas", "protobuf", "absl-py", "immutabledict", "typing-extensions")}, "scope": "local environment observation; not remote CI evidence"}
    write_json("artifacts/environment.json", result)
    print(result)
