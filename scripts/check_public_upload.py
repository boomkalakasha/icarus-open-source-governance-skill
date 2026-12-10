"""Read-only final release check: signed export, exact assets, and real Git blobs."""
from __future__ import annotations
import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import final_public_gate as gate
from package_sources import INCLUDES, git, selected

def verify_release(root, source_root, packet, asset_paths):
    if Path(git(source_root, 'rev-parse', '--show-toplevel').decode().strip()).resolve() != source_root.resolve():
        raise ValueError('upload-source-must-be-actual-git-root')
    if len(asset_paths) != len(set(asset_paths)):
        raise ValueError('duplicate-upload-asset')
    identity, errors = gate.snapshot(root)
    if errors:
        raise ValueError('unsafe-upload-export')
    approved = packet['payload'].get('uploadAssets')
    actual = [item for item in identity['files'] if item['path'] in asset_paths]
    if approved != sorted(actual, key=lambda item: item['path']) or len(actual) != len(asset_paths):
        raise ValueError('upload-set-not-approved')
    manifest = gate.load_json(root / 'manifest.json')
    if manifest.get('sourceTree') != 'clean' or manifest.get('sourceMode') != 'fixed-commit':
        raise ValueError('release-requires-fixed-clean-commit')
    commit = git(source_root, 'rev-parse', 'HEAD').decode().strip()
    if manifest['sourceCommit'] != commit:
        raise ValueError('release-source-commit-mismatch')
    version = git(source_root, 'show', commit + ':VERSION').decode().strip()
    if manifest['version'] != version:
        raise ValueError('release-version-mismatch')
    notes = next((row for row in identity['files'] if row['path'] == 'release-notes.md'), None)
    if packet['payload'].get('releaseMetadata') != {'tag': 'v' + version, 'title': 'v' + version, 'notes': notes} or notes is None:
        raise ValueError('release-metadata-not-approved')
    if not packet['payload']['operation']['destination'].endswith('/releases/tag/v' + version):
        raise ValueError('release-tag-destination-mismatch')
    source = {}
    for row in git(source_root, 'ls-tree', '-r', '-z', commit).split(b'\0'):
        if not row:
            continue
        metadata, name = row.split(b'\t', 1)
        mode, kind, oid = metadata.decode().split()
        name = name.decode('utf-8', errors='strict')
        if selected(name):
            if mode not in {'100644', '100755'} or kind != 'blob':
                raise ValueError('unsafe-release-source-type')
            source[name] = (oid, hashlib.sha256(git(source_root, 'cat-file', 'blob', oid)).hexdigest())
    if any(not any(name == prefix or name.startswith(prefix + '/') for name in source) for prefix in INCLUDES):
        raise ValueError('release-source-required-members-missing')
    staged = manifest['stagedFiles']
    if len(staged) != len({row['path'] for row in staged}) or set(source) != {row['path'] for row in staged}:
        raise ValueError('release-member-source-set-mismatch')
    for row in staged:
        if (row.get('gitBlob'), row['sha256']) != source[row['path']]:
            raise ValueError('release-member-source-hash-mismatch')
    artifacts = manifest['artifacts']
    artifact_names = [row['name'] for row in artifacts]
    expected_names = {'icarus-open-source-governance.skill',
                      'icarus-open-source-governance-' + version + '.zip'}
    if len(artifacts) != 2 or set(artifact_names) != expected_names:
        raise ValueError('unexpected-release-archives')
    if set(asset_paths) != expected_names | {'SHA256SUMS.txt'}:
        raise ValueError('unexpected-upload-assets')
    if {item['path'] for item in identity['files']} != set(asset_paths) | {'manifest.json', 'release-notes.md'}:
        raise ValueError('extra-or-missing-upload-export-file')
    expected_sums = set()
    for artifact in artifacts:
        path = root / artifact['name']
        if gate.file_digest(path) != artifact['sha256']:
            raise ValueError('release-archive-changed')
        expected_sums.add(artifact['sha256'] + '  ' + artifact['name'])
        with zipfile.ZipFile(path) as archive:
            names = [info.filename for info in archive.infolist()]
            if len(names) != len(set(names)) or set(names) != set(source):
                raise ValueError('release-archive-member-set-mismatch')
            for name in names:
                if hashlib.sha256(archive.read(name)).hexdigest() != source[name][1]:
                    raise ValueError('release-archive-member-changed')
    if set((root / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines()) != expected_sums:
        raise ValueError('release-checksum-list-mismatch')
    return {'status': 'UPLOAD_GATE_PASS', 'sourceCommit': commit,
            'assets': sorted(actual, key=lambda item: item['path']),
            'boundary': '仅核对实际字节与审批；仍需真实发布权限，不执行上传。'}

def check(root, source_root, packet_path, trust_path, destination, asset_paths):
    root, source_root = root.resolve(strict=True), source_root.resolve(strict=True)
    for name in asset_paths:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
            raise ValueError('unsafe-upload-asset-path')
    result = gate.evaluate(root, packet_path, trust_path, 'release', destination)
    if result['status'] != 'EVIDENCE_GATE_PASS':
        return result
    # Freeze private controls for the longer Git/member check as well.
    packet_raw, trust_raw = packet_path.read_bytes(), trust_path.read_bytes()
    if result['privateControlIdentity'] != {'packetSha256': gate.digest(packet_raw),
                                           'trustSha256': gate.digest(trust_raw)}:
        raise ValueError('upload-private-controls-changed-between-gates')
    packet = gate.parse_json(packet_raw)
    controls = [(packet_path, packet_path.resolve(), gate.digest(packet_raw)),
                (trust_path, trust_path.resolve(), gate.digest(trust_raw))]
    for row in packet['payload']['evidence']:
        path = packet_path.parent / row['path']
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(packet_path.parent.resolve()) or resolved.is_relative_to(root):
            raise ValueError('unsafe-upload-private-evidence-path')
        controls.append((path, resolved, row['sha256']))
    verified = verify_release(root, source_root, packet, asset_paths)
    if gate.snapshot(root)[0]['sha256'] != result['candidateSha256']:
        raise ValueError('upload-export-changed-after-check')
    if git(source_root, 'rev-parse', 'HEAD').decode().strip() != verified['sourceCommit']:
        raise ValueError('upload-source-commit-changed-after-check')
    if any(path.resolve(strict=True) != resolved or gate.file_digest(path) != sha
           for path, resolved, sha in controls):
        raise ValueError('upload-private-controls-changed-after-check')
    expiry = datetime.fromisoformat(packet['payload']['expiresAt'].replace('Z', '+00:00'))
    if datetime.now(timezone.utc) > expiry:
        raise ValueError('upload-approval-expired-after-check')
    verified['candidateSha256'] = result['candidateSha256']
    return verified

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'source-root', 'packet', 'trust'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--asset', action='append', required=True)
    args = parser.parse_args()
    try:
        result = check(args.root, args.source_root, args.packet, args.trust, args.destination, args.asset)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['status'] == 'UPLOAD_GATE_PASS' else 1
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        print(json.dumps({'status': 'HOLD', 'findings': [{'rule': 'invalid-or-changed-public-upload'}]}))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
