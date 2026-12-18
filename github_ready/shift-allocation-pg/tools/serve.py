import _bootstrap
import argparse
import uvicorn
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8767)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('use a local unprivileged port from 1024 to 65535')
    uvicorn.run('shift_api.app:app', host='127.0.0.1', port=args.port, access_log=False, log_level='warning')
