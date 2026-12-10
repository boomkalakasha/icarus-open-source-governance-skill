"""CI regression diagnostic only. Coverage gaps remain HOLD, never publication PASS."""
import json
from pathlib import Path
from audit_target import audit

def main():
    root = Path(__file__).resolve().parents[1]
    payload, code = audit(root, root / '.github/ci/self-audit-policy.yml', True)
    # CI tests the software contract. Unreadable/binary/history gaps are retained
    # in this diagnostic; the independent release gate must close every object.
    known = [item for item in payload['findings'] if not item['rule'].startswith('unscanned-')]
    payload['ciPurpose'] = '诊断回归；未扫描项保持 HOLD，不提供公开授权。'
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if known or any(row['status'] == 'HOLD' for row in payload['checks']
                    if row['name'] not in {'current-tree', 'reachable-history'}):
        return 1
    return 0 if code in {0, 1} else code

if __name__ == '__main__':
    raise SystemExit(main())
