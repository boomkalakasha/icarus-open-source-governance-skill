"""Materialize bounded approval evidence from protected environment secrets; no upload."""
import base64
import json
import os
from pathlib import Path, PurePosixPath
import final_public_gate as gate

def materialize(destination, bundle, trust):
    destination = destination.resolve()
    if destination.exists():
        raise ValueError('private-approval-directory-must-be-new')
    if len(bundle) > 8_000_000 or len(trust) > 1_000_000:
        raise ValueError('private-control-input-too-large')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate-private-input-key')
            result[key] = value
        return result
    def strict(raw):
        return json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite-input')))
    packet_bundle, trusted = strict(bundle), strict(trust)
    entries = packet_bundle['evidenceFiles']
    if not isinstance(entries, dict) or len(entries) > 500:
        raise ValueError('invalid-evidence-bundle')
    decoded = {}
    for name, content in entries.items():
        path = PurePosixPath(name)
        if (not path.parts or name != path.as_posix() or path.is_absolute() or '..' in path.parts or
                '\\' in name or ':' in name or path.parts[0] in {'packet.json', 'trust.json'} or
                any(ord(c) < 32 for c in name)):
            raise ValueError('unsafe-private-evidence-path')
        if any(parent.as_posix() in entries for parent in path.parents if parent.parts):
            raise ValueError('colliding-private-evidence-paths')
        decoded[name] = base64.b64decode(content, validate=True)
    if sum(len(data) for data in decoded.values()) > 8_000_000:
        raise ValueError('evidence-bundle-too-large')
    destination.mkdir(parents=True, mode=0o700)
    for name, raw in decoded.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (destination / 'packet.json').write_bytes(gate.canonical(packet_bundle['packet']))
    (destination / 'trust.json').write_bytes(gate.canonical(trusted))

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    try:
        materialize(args.directory, os.environ.get('ICARUS_PRIVATE_APPROVAL_BUNDLE', ''),
                    os.environ.get('ICARUS_FINAL_TRUST_JSON', ''))
        print('Private approval inputs ready; no content printed.')
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit('HOLD: protected private approval inputs are missing or invalid.')
