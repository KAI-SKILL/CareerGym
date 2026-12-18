"""Finite safe SQL inspection; no credential/hash/token fields."""
import _bootstrap
import argparse
import json
from shift_api.db import connect
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--identities',action='store_true')
    args=parser.parse_args()
    with connect() as connection:
        if args.identities:
            rows=connection.execute('''SELECT p.principal_id,p.tenant_id,p.role,p.employee_id,p.source_system,s.site_id,
                p.enabled,(p.expires_at>now()) AS currently_valid FROM principals p
                JOIN principal_sites s USING(principal_id) ORDER BY p.principal_id,s.site_id''').fetchall()
        else:
            rows=connection.execute('''SELECT s.shift_id,s.site_id,s.required_headcount,s.capacity,
                count(a.assignment_id) FILTER(WHERE a.state='active') AS active
                FROM shifts s LEFT JOIN assignments a USING(shift_id)
                GROUP BY s.shift_id,s.site_id,s.required_headcount,s.capacity ORDER BY s.shift_id''').fetchall()
    print(json.dumps(rows,ensure_ascii=True,indent=2))
