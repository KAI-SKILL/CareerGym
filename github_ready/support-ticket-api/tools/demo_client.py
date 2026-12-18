"""Operate the running local API; repeat-safe create, read-before-update."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", default="evidence/manual-demo.json")
    args = parser.parse_args()
    if not args.base_url.startswith("http://127.0.0.1:"):
        parser.error("This teaching client only sends synthetic data to the local loopback service")
    records = []
    def call(method, path, body=None, key=None):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        request = Request(args.base_url.rstrip("/") + path,
                          data=None if body is None else json.dumps(body).encode(), headers=headers, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            result = json.loads(response.read())
            records.append({"method": method, "path": path, "status": response.status, "response": result})
            if response.status >= 400:
                raise RuntimeError(f"Unexpected HTTP {response.status}: {result}")
            return result
    created = call("POST", "/tickets", {"title": "Synthetic demonstration ticket", "affected": 10, "downtime": False}, "manual-demo-001")
    path = "/tickets/" + created["id"]
    current = call("GET", path)
    if current["status"] == "open":
        call("PATCH", path, {"expected_version": current["version"], "changes": {"status": "in_progress"}})
    call("GET", path + "/audit")
    output = Path(args.output); output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"kind": "synthetic_local_demo", "requests": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ticket_id": created["id"], "requests": len(records), "output": str(output)}))


if __name__ == "__main__":
    main()
