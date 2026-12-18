import _bootstrap
import json
import platform
from shift_api.db import connect, EnvironmentBlocked

def main():
    try:
        with connect() as connection:
            version = connection.info.server_version
        print(json.dumps({'status':'ready','python':platform.python_version(),'postgres_version_num':version}))
        return 0
    except EnvironmentBlocked as error:
        print(json.dumps({'status':'environment_blocked','reason':str(error)}))
        return 2
if __name__ == '__main__':
    raise SystemExit(main())
