"""python -m ticket_api --db runtime/tickets.sqlite3 --port 8000"""
import argparse
import uvicorn
from .app import create_app


def main():
    parser = argparse.ArgumentParser(description="Run the local synthetic ticket API")
    parser.add_argument("--db", default="runtime/tickets.sqlite3")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    uvicorn.run(create_app(args.db), host="127.0.0.1", port=args.port, access_log=True)


if __name__ == "__main__":
    main()
