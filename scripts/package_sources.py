"""Export only Git-tracked reviewed files, never directory-enumerated extras."""
from __future__ import annotations
import argparse
import hashlib
import json
import subprocess
from pathlib import Path, PurePosixPath

INCLUDES = ('SKILL.md', 'README.md', 'README.zh-CN.md', 'LICENSE', 'CHANGELOG.md',
            'CONTRIBUTING.md', 'SECURITY.md', 'SUPPORT.md', 'CODE_OF_CONDUCT.md',
            'compatibility.md', 'VERSION', '.icarus-open-source.example.yml',
            'actions', 'assets', 'docs/brand', 'schemas', 'references', 'templates',
            'scripts', 'evals', '.github')

def git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, check=False)
    if result.returncode:
        raise ValueError('package-requires-valid-git-checkout')
    return result.stdout

def selected(name):
    return any(name == prefix or name.startswith(prefix + '/') for prefix in INCLUDES)

def export(root, stage, release=False):
    root, stage = root.resolve(strict=True), stage.resolve()
    if Path(git(root, 'rev-parse', '--show-toplevel').decode().strip()).resolve() != root:
        raise ValueError('package-root-must-be-git-toplevel')
    commit = git(root, 'rev-parse', 'HEAD').decode().strip()
    dirty = bool(git(root, 'status', '--porcelain', '--untracked-files=all'))
    if release and dirty:
        raise ValueError('release-requires-clean-reviewed-commit')
    entries = git(root, 'ls-tree', '-r', '-z', commit).split(b'\0')
    fixed = {}
    for entry in entries:
        if not entry:
            continue
        metadata, raw_name = entry.split(b'\t', 1)
        mode, kind, oid = metadata.decode('ascii').split()
        name = raw_name.decode('utf-8', errors='strict')
        path = PurePosixPath(name)
        if not selected(name):
            continue
        if (path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name
                or any(ord(c) < 32 for c in name) or mode not in {'100644', '100755'} or kind != 'blob'):
            raise ValueError('unsafe-or-nonregular-git-package-member')
        source = root / name
        if source.is_symlink() or not source.resolve().is_relative_to(root) or not source.is_file():
            raise ValueError('unavailable-or-linked-package-source')
        committed = git(root, 'cat-file', 'blob', oid)
        data = source.read_bytes()
        if release and data != committed:
            raise ValueError('package-source-differs-from-reviewed-commit')
        fixed[name] = (data, oid)
    if any(not any(name == prefix or name.startswith(prefix + '/') for name in fixed) for prefix in INCLUDES):
        raise ValueError('required-package-source-not-tracked')
    if stage.exists():
        raise ValueError('package-stage-must-be-new')
    stage.mkdir(parents=True)
    items = []
    for name in sorted(fixed):
        data, oid = fixed[name]
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        items.append({'path': name, 'sha256': hashlib.sha256(data).hexdigest(),
                      'bytes': len(data), 'gitBlob': oid})
    if git(root, 'rev-parse', 'HEAD').decode().strip() != commit:
        raise ValueError('source-commit-changed-during-packaging')
    if any(hashlib.sha256((root / item['path']).read_bytes()).hexdigest() != item['sha256'] for item in items):
        raise ValueError('source-files-changed-during-packaging')
    return {'sourceCommit': commit, 'sourceTree': 'dirty' if dirty else 'clean',
            'sourceMode': 'fixed-commit' if release else 'tracked-working-tree-preview',
            'stagedFiles': items}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--release', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.root, args.stage, args.release), ensure_ascii=False))
        return 0
    except (OSError, ValueError, UnicodeError):
        print('HOLD: unsafe, untracked, unavailable or changed packaging source')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
