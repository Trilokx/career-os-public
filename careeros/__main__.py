from __future__ import annotations

import argparse
import json

from . import db

def main() -> None:
    parser = argparse.ArgumentParser(prog='careeros')
    parser.add_argument('command', choices=['setup', 'cv-import', 'serve', 'worker', 'assess', 'google-auth', 'scan-mail', 'alerts-setup', 'restore-test', 'offsite-setup'])
    parser.add_argument('--port', type=int, default=8790)
    parser.add_argument('path', nargs='?', help='cv-import: JSON file with the master CV')
    args = parser.parse_args()
    if args.command == 'setup':
        applied = db.setup()
        from .tracks import backfill
        with db.connect(db.admin_dsn()) as conn:
            classified = backfill(conn)
            conn.commit()
        print(json.dumps({'applied': applied, 'classified': classified}))
    elif args.command == 'cv-import':
        from pathlib import Path
        from . import package
        with db.connect(db.app_dsn()) as conn:
            cv = package.save_master(conn, json.loads(Path(args.path).read_text(encoding='utf-8')))
            conn.commit()
        print(json.dumps({'cv_master': cv.name, 'roles': len(cv.experience), 'projects': len(cv.projects)}))
    elif args.command == 'worker':
        from .worker import main as worker_main
        worker_main()
    elif args.command == 'google-auth':
        from .gmail import authorize
        authorize()
    elif args.command == 'alerts-setup':
        from .alerts import setup as alerts_setup
        alerts_setup()
    elif args.command == 'offsite-setup':
        from .offsite import setup as offsite_setup
        offsite_setup()
    elif args.command == 'restore-test':
        from .worker import run_job
        print(json.dumps(run_job('backup_verify', force=True), default=str))
    elif args.command == 'scan-mail':
        from .worker import run_job
        from . import ai
        print(json.dumps(run_job('scan_mail', client=ai.client_from_env(), force=True), default=str))
    elif args.command == 'assess':
        from .worker import run_job
        from . import ai
        print(json.dumps(run_job('assess_selected', client=ai.client_from_env()), default=str))
    else:
        import uvicorn
        from .api.app import create_app
        uvicorn.run(create_app(port=args.port), host='127.0.0.1', port=args.port, log_level='warning', proxy_headers=False)


if __name__ == '__main__':
    main()
