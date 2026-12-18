"""Start the local CareerGym learning workspace."""
import argparse
import os
from pathlib import Path
import sys
import threading
import webbrowser
import re


def main():
    print('Python: ' + sys.version.split()[0], flush=True)
    print('Interpreter: ' + sys.executable, flush=True)
    if sys.version_info < (3, 11):
        print('This interpreter is too old. CareerGym needs Python 3.11 or newer.')
        print('If another terminal shows a compatible Python, open the project folder there and run: python run.py')
        print('See docs/windows_startup.md to select an existing interpreter.')
        return 1
    parser = argparse.ArgumentParser(description='CareerGym local course map and Python, SQL, Docker, Git, rules and project handbooks')
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--preview', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--host', default=None, help=argparse.SUPPRESS)
    parser.add_argument('--strictPort', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.preview:
        os.environ['CAREERGYM_PREVIEW'] = '1'
    from server import create_server
    home = Path(__file__).resolve().parent
    data = (args.data_dir or home / 'user_data').resolve()
    from session_lock import SessionLock, AlreadyRunning
    session = None
    try:
        session = SessionLock(data)
        session.acquire()
    except AlreadyRunning as existing:
        print('CareerGym is already using this learner folder. Reuse the existing window.')
        if existing.url and re.fullmatch(r'http://127\.0\.0\.1:\d{1,5}', existing.url):
            print('Open: ' + existing.url)
            if not args.no_browser and not args.preview:
                webbrowser.open(existing.url + '/catalog')
        return 0
    except OSError as exc:
        if session is not None:
            session.close()
        print('Could not open learner folder:', exc)
        return 1
    try:
        port = args.port if args.port is not None else int(os.environ.get('PORT', '8765'))
        host = (args.host or '0.0.0.0') if args.preview else '127.0.0.1'
        try:
            httpd = create_server(data, host=host, port=port)
        except OSError as exc:
            if args.port is None and not args.preview and getattr(exc, 'errno', None) in (48, 98, 10048):
                httpd = create_server(data, host=host, port=0)
            else:
                raise
    except (OSError, RuntimeError, ValueError) as exc:
        print('Could not start CareerGym:', exc)
        print('Existing records were kept. Check the port, folder access, or workspace identity file.')
        session.close()
        return 1
    url = 'http://127.0.0.1:%d' % httpd.server_address[1]
    try:
        session.update(url)
    except OSError as exc:
        httpd.server_close()
        session.close()
        print('Could not record local session:', exc)
        return 1
    print('\nCareerGym Portfolio - Course map, five workspaces and project handbooks', flush=True)
    print('Open: ' + url, flush=True)
    print('Course map: ' + url + '/catalog', flush=True)
    print('Your drafts and files: ' + str(data), flush=True)
    print('Keep this terminal open. Press Ctrl+C to stop. Drafts remain saved.\n', flush=True)
    if not args.no_browser and not args.preview:
        timer = threading.Timer(0.6, lambda: webbrowser.open(url + '/catalog'))
        timer.daemon = True
        timer.start()
    try:
        httpd.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print('\nCareerGym stopped. Your saved work is kept.')
    finally:
        try:
            httpd.server_close()
        finally:
            session.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
