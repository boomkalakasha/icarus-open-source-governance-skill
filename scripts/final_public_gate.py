"""Verify a signed, private approval packet against an exact public export snapshot.

This checks evidence integrity and recorded decisions, not substantive legality.
Only an export directory without Git history is supported; other scopes HOLD.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import stat
import struct
import sys
import time
import unicodedata
import zipfile
import zlib
from datetime import datetime, timezone, timedelta
from pathlib import Path, PurePosixPath

from scan_public_risks import compile_rules, findings_for_text, structured_text
from external_tools import run_fixed_tool

FORMAT = 'icarus-final-public-gate-v2'
TOPICS = {'ownership', 'confidentiality', 'third-party-license', 'privacy-data',
          'cross-border-export', 'dual-use-abuse', 'security-response'}
SCOPES = {'git-history', 'host-metadata', 'lfs-submodules', 'containers-models-data',
          'build-ci-logs', 'release-assets'}
ROLES = {'rights', 'legal', 'security'}
MAX_BYTES = 8_000_000
MAX_ENTRIES = 5000


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate-json-key')
            result[key] = value
        return result
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite-json')))


def load_json(path):
    return parse_json(path.read_bytes())


def snapshot(root):
    """No exclusions, no execution, no symlink following. Inventory ignored files too."""
    root = root.resolve(strict=True)
    files, errors = [], []
    def walk_error(error):
        raise error
    for current, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
        for name in list(dirs):
            p = Path(current) / name
            if p.is_symlink() or p.is_junction():
                errors.append({'location': p.relative_to(root).as_posix(), 'rule': 'linked-directory'})
                dirs.remove(name)
            elif name.casefold() == '.git':
                errors.append({'location': p.relative_to(root).as_posix(), 'rule': 'history-outside-export-scope'})
                dirs.remove(name)
        for name in names:
            p = Path(current) / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink() or not stat.S_ISREG(p.stat(follow_symlinks=False).st_mode):
                errors.append({'location': rel, 'rule': 'linked-or-special-file'})
                continue
            if name.casefold() == '.git':
                errors.append({'location': rel, 'rule': 'history-outside-export-scope'})
            files.append({'path': rel, 'sha256': file_digest(p), 'bytes': p.stat().st_size})
    files.sort(key=lambda x: x['path'])
    if not files:
        errors.append({'location': '.', 'rule': 'empty-export'})
    return {'format': FORMAT, 'files': files, 'sha256': digest(canonical(files))}, errors


def check_content(root, identity, patterns):
    rules = compile_rules(patterns)
    findings, unscanned, observed = [], [], {}
    budget = [MAX_BYTES * 8, MAX_ENTRIES]
    if len(identity['files']) > MAX_ENTRIES:
        return [{'location': '.', 'rule': 'scan-resource-limit'}], [], observed

    def inspect(raw, location, depth=0):
        observed[location] = digest(raw)
        budget[0] -= len(raw)
        budget[1] -= 1
        if len(raw) > MAX_BYTES or budget[0] < 0 or budget[1] < 0:
            findings.append({'location': location, 'rule': 'scan-resource-limit'})
            return
        if (location.lower().endswith(('.tar', '.gz', '.tgz', '.rar', '.7z', '.bz2', '.xz', '.zst', '.cab', '.iso', '.dmg'))
                or raw.startswith((b'\x1f\x8b', b'BZh', b'\xfd7zXZ\x00', b'7z\xbc\xaf\x27\x1c', b'Rar!'))):
            findings.append({'location': location, 'rule': 'unsupported-archive-format'})
            return
        is_archive = location.lower().endswith(('.zip', '.skill', '.jar', '.war')) or raw[:4] == b'PK\x03\x04'
        if is_archive:
            if depth >= 3:
                findings.append({'location': location, 'rule': 'archive-depth-limit'})
                return
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    entries = archive.infolist()
                    if len(entries) > budget[1] or sum(x.file_size for x in entries) > budget[0]:
                        raise ValueError('archive-member-limit')
                    verify_zip_regions(raw, archive, entries)
                    seen = set()
                    for info in entries:
                        member = PurePosixPath(info.filename)
                        normalized = unicodedata.normalize('NFC', member.as_posix()).casefold().rstrip('/')
                        unsafe = (normalized in seen or member.is_absolute() or
                                  '..' in member.parts or '\\' in info.filename or ':' in info.filename or
                                  any(ord(x) < 32 for x in info.orig_filename) or
                                  bool(info.flag_bits & 1) or stat.S_ISLNK(info.external_attr >> 16) or
                                  (info.is_dir() and info.file_size != 0))
                        seen.add(normalized)
                        if unsafe or info.file_size > MAX_BYTES or info.file_size > budget[0]:
                            raise ValueError('unsafe-or-oversize-archive-member')
                        findings.extend({'location': location + '!/' + info.filename, 'line': f.line, 'rule': f.rule}
                                        for f in findings_for_text('archive-name', location, info.orig_filename, rules))
                        if not info.is_dir():
                            inspect(archive.read(info), location + '!/' + info.filename, depth + 1)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError, struct.error, zlib.error):
                findings.append({'location': location, 'rule': 'archive-not-fully-scanned'})
            return
        try:
            encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
            text = raw.decode(encoding, errors='strict')
            if '\x00' in text:
                raise UnicodeError('NUL')
        except UnicodeError:
            unscanned.append({'location': location, 'sha256': digest(raw), 'reason': 'non-text-or-unknown-encoding'})
            return
        if location.lower().endswith('.json') or text.lstrip().startswith(('{', '[')):
            try:
                text = structured_text(text, location)
            except (ValueError, TypeError, RecursionError):
                findings.append({'location': location, 'rule': 'json-not-fully-parsed'})
        findings.extend({'location': f.location, 'line': f.line, 'rule': f.rule}
                        for f in findings_for_text('final-export', location, text, rules))
    for item in identity['files']:
        findings.extend({'location': item['path'], 'line': f.line, 'rule': f.rule}
                        for f in findings_for_text('export-name', item['path'], item['path'], rules))
        if item['bytes'] > MAX_BYTES:
            findings.append({'location': item['path'], 'rule': 'scan-resource-limit'})
        else:
            inspect((root / item['path']).read_bytes(), item['path'])
    return findings, unscanned, observed


def verify_zip_regions(raw, archive, entries):
    """Accept bounded, contiguous ZIP32 only. Unknown regions never become PASS."""
    if archive.comment:
        raise ValueError('archive-comment-not-supported')
    cursor = 0
    for info in sorted(entries, key=lambda item: item.header_offset):
        if info.header_offset != cursor or info.extra or info.comment or info.flag_bits & ~0x800:
            raise ValueError('archive-region-not-supported')
        header = struct.unpack_from('<4s5H3I2H', raw, cursor)
        signature, version, flags, method, _, _, crc, size, plain_size, name_size, extra_size = header
        expected_name = info.orig_filename.encode('utf-8' if flags & 0x800 else 'cp437')
        if (signature != b'PK\x03\x04' or version > 20 or flags != info.flag_bits or
                method not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED} or method != info.compress_type or
                extra_size or size != info.compress_size or plain_size != info.file_size or crc != info.CRC or
                (method == zipfile.ZIP_STORED and size != plain_size) or
                raw[cursor + 30:cursor + 30 + name_size] != expected_name):
            raise ValueError('local-archive-header-not-supported')
        start = cursor + 30 + name_size
        cursor = start + size
        if cursor > len(raw) or info.file_size > MAX_BYTES:
            raise ValueError('archive-data-limit')
        if method == zipfile.ZIP_DEFLATED:
            decoder = zlib.decompressobj(-15)
            plain = decoder.decompress(raw[start:cursor], MAX_BYTES + 1)
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or len(plain) != plain_size:
                raise ValueError('compressed-region-not-fully-consumed')
    central_start = cursor
    for info in entries:
        header = struct.unpack_from('<4s6H3I5H2I', raw, cursor)
        if header[0] != b'PK\x01\x02' or header[11] or header[12] or header[13]:
            raise ValueError('central-directory-region-not-supported')
        cursor += 46 + header[10]
    central_size = cursor - central_start
    end = struct.unpack_from('<4s4H2IH', raw, cursor)
    if (end != (b'PK\x05\x06', 0, 0, len(entries), len(entries), central_size, central_start, 0)
            or cursor + 22 != len(raw)):
        raise ValueError('archive-prefix-tail-or-unaccounted-region')


def outside(path, root):
    return not path.resolve().is_relative_to(root.resolve())


def evaluate(root, packet_path, trust_path, action, destination, now=None):
    started = time.monotonic()
    now = now or datetime.now(timezone.utc)
    errors = []
    def require(condition, rule, location='packet'):
        if not condition:
            errors.append({'location': location, 'rule': rule})
    if not (outside(packet_path, root) and outside(trust_path, root)):
        raise ValueError('private-control-file-in-export')
    packet_raw, trust_raw = packet_path.read_bytes(), trust_path.read_bytes()
    packet, trust = parse_json(packet_raw), parse_json(trust_raw)
    controls = [(packet_path, packet_path.resolve(strict=True), digest(packet_raw)),
                (trust_path, trust_path.resolve(strict=True), digest(trust_raw))]
    payload = packet['payload']
    identity, inventory_errors = snapshot(root)
    errors.extend(inventory_errors)
    require(payload['format'] == FORMAT and trust['format'] == FORMAT, 'unsupported-format')
    require(payload['candidate'] == identity, 'candidate-changed')
    require(payload['trustSha256'] == digest(canonical(trust)), 'trust-policy-changed')
    require(payload['operation'] == {'action': action, 'destination': destination}, 'operation-not-approved')
    require(action in {'create-public-repository', 'public-push', 'public-pr', 'tag', 'release', 'public-upload'}, 'unsupported-public-action')
    require(payload['origin'] in {'enterprise', 'personal', 'mixed'}, 'unknown-origin')
    require(isinstance(payload['jurisdictions'], list) and bool(payload['jurisdictions']) and
            all(isinstance(x, str) and x.strip() for x in payload['jurisdictions']), 'jurisdiction-missing')
    issued, expires = [datetime.fromisoformat(payload[k].replace('Z', '+00:00')) for k in ('issuedAt', 'expiresAt')]
    require(issued.tzinfo is not None and expires.tzinfo is not None, 'timezone-required')
    require(issued <= now <= expires and 0 < (expires - issued).total_seconds() <= 172800, 'approval-expired-or-future')

    refs = {}
    for evidence in payload['evidence']:
        eid, rel = evidence['id'], evidence['path']
        p = (packet_path.parent / rel).resolve(strict=True)
        if not (p.is_relative_to(packet_path.parent.resolve()) and outside(p, root)):
            require(False, 'unsafe-evidence-path', eid)
            continue
        require(eid not in refs, 'duplicate-evidence-id', eid)
        require(p.is_file() and file_digest(p) == evidence['sha256'], 'evidence-changed', eid)
        controls.append((packet_path.parent / rel, p, evidence['sha256']))
        refs[eid] = evidence
    def referenced(ids):
        return isinstance(ids, list) and bool(ids) and all(x in refs for x in ids)
    decisions = payload['decisions']
    require(set(decisions) == TOPICS, 'legal-topic-coverage-missing')
    for topic, decision in decisions.items():
        require(decision['status'] in {'cleared', 'not-applicable'} and bool(decision['rationale'].strip())
                and referenced(decision['evidence']), 'unresolved-decision', topic)
    if payload['origin'] in {'enterprise', 'mixed'}:
        require(decisions['ownership']['status'] == 'cleared', 'enterprise-rights-not-cleared')
        require(referenced(payload['enterpriseAuthorization']), 'enterprise-authorization-missing')
    coverage = payload['coverage']
    require(set(coverage) == SCOPES, 'publication-scope-coverage-missing')
    for scope, row in coverage.items():
        require(row['status'] in {'reviewed', 'not-exposed'} and bool(row['rationale'].strip())
                and referenced(row['evidence']), 'scope-unresolved', scope)
    covered = set()
    for row in payload['provenance']:
        require(bool(row['owner'].strip()) and bool(row['source'].strip()) and referenced(row['evidence']), 'provenance-incomplete')
        covered.update(row['paths'])
    require(covered == {x['path'] for x in identity['files']}, 'file-rights-inventory-mismatch')

    # Only externally controlled trust keys can approve this complete payload.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    keys = trust['reviewers']
    decoded_keys = {}
    for reviewer, record in keys.items():
        raw_key = base64.b64decode(record['publicKey'], validate=True)
        require(len(raw_key) == 32 and base64.b64encode(raw_key).decode('ascii') == record['publicKey'],
                'noncanonical-reviewer-key')
        decoded_keys[reviewer] = raw_key
    require(len(set(decoded_keys.values())) == len(keys), 'reviewer-key-reused')
    roles, people = set(), set()
    for approval in packet['approvals']:
        reviewer, role = approval['reviewer'], approval['role']
        require(reviewer != payload['initiator'], 'self-approval')
        if reviewer not in keys or role not in keys[reviewer]['roles']:
            require(False, 'untrusted-reviewer-or-role')
            continue
        try:
            key = Ed25519PublicKey.from_public_bytes(decoded_keys[reviewer])
            key.verify(base64.b64decode(approval['signature'], validate=True),
                       canonical({'format': FORMAT, 'reviewer': reviewer, 'role': role, 'payload': payload}))
            roles.add(role)
            people.add(reviewer)
        except (ValueError, InvalidSignature):
            require(False, 'invalid-review-signature')
    require(roles == ROLES and len(people) >= 3, 'independent-reviews-missing')
    findings, unscanned, observed = check_content(root, identity, trust.get('forbiddenPatterns', []))
    errors.extend(findings)
    # Prose, screenshots, customer context and business secrets cannot be proved
    # safe by regex. Every actual object, including archive members, needs review.
    content_reviews = {}
    for row in payload.get('contentReviews', []):
        location = row.get('location')
        require(location not in content_reviews, 'duplicate-content-review', location or 'packet')
        content_reviews[location] = row
    require(set(content_reviews) == set(observed), 'content-review-coverage-missing')
    for location, sha256 in observed.items():
        row = content_reviews.get(location, {})
        require(row.get('sha256') == sha256 and referenced(row.get('evidence')) and
                bool(row.get('rationale', '').strip()), 'content-review-missing-or-changed', location)
    # A required mature scanner runs now on the exact frozen export. Neither
    # signed "PASS" prose nor a candidate-provided config is executable evidence.
    tool_policy = trust.get('tools', {})
    scanner_policy = tool_policy.get('gitleaks', {}) if isinstance(tool_policy, dict) else {}
    require(isinstance(scanner_policy, dict) and isinstance(scanner_policy.get('sha256'), str)
            and len(scanner_policy.get('sha256', '')) == 64
            and bool(scanner_policy.get('version')), 'trusted-scanner-policy-missing')
    tool_checks = []
    if scanner_policy.get('sha256') and scanner_policy.get('version') and not inventory_errors:
        tool_check = run_fixed_tool('gitleaks', root, scope='export', expected_sha256=scanner_policy['sha256'])
        tool_checks.append(tool_check)
        require(tool_check.get('status') == 'PASS' and
                tool_check.get('executableSha256') == scanner_policy['sha256'] and
                tool_check.get('version') == scanner_policy['version'],
                'required-scanner-unavailable-failed-or-untrusted', 'gitleaks')
    media_reviews = {x['location']: x for x in payload['nonTextReviews']}
    for item in unscanned:
        review = media_reviews.get(item['location'], {})
        require(review.get('sha256') == item['sha256'] and referenced(review.get('evidence'))
                and bool(review.get('rationale', '').strip()), 'unscanned-content-needs-review', item['location'])
    require(set(media_reviews).issubset(observed), 'nontext-review-unknown-location')
    final_identity, final_errors = snapshot(root)
    errors.extend(final_errors)
    require(final_identity == identity, 'candidate-changed-during-check')
    for path, expected_path, expected_hash in controls:
        try:
            unchanged = path.resolve(strict=True) == expected_path and file_digest(path) == expected_hash
        except OSError:
            unchanged = False
        require(unchanged, 'private-control-changed-during-check', 'private-control')
    finished = now + timedelta(seconds=time.monotonic() - started)
    require(issued <= finished <= expires, 'approval-expired-during-check')
    return {'format': FORMAT, 'status': 'HOLD' if errors else 'EVIDENCE_GATE_PASS',
            'displayStatus': '禁止公开' if errors else '凭证门禁通过，仍须核对实际发布授权',
            'candidateSha256': identity['sha256'], 'checkedAt': finished.isoformat(),
            'operation': {'action': action, 'destination': destination},
            'inventory': identity['files'], 'unscanned': unscanned, 'findings': errors,
            'contentInventory': [{'location': key, 'sha256': value} for key, value in sorted(observed.items())],
            'toolChecks': tool_checks,
            'privateControlIdentity': {'packetSha256': digest(packet_raw), 'trustSha256': digest(trust_raw)},
            'boundary': '签名证明受信密钥确认了这一候选与凭证；不证明法律结论正确，也不证明已经公开发布。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--inventory', action='store_true')
    parser.add_argument('--packet', type=Path)
    parser.add_argument('--trust', type=Path)
    parser.add_argument('--action')
    parser.add_argument('--destination')
    args = parser.parse_args()
    try:
        if args.inventory:
            identity, errors = snapshot(args.root)
            findings, unscanned, observed = check_content(args.root, identity, [])
            errors.extend(findings)
            result = {'status': 'HOLD' if errors else 'INVENTORY_ONLY', 'candidate': identity, 'findings': errors,
                      'unscanned': unscanned,
                      'contentInventory': [{'location': key, 'sha256': value} for key, value in sorted(observed.items())],
                      'boundary': '清单与诊断不是审批；每项内容、外部范围与可信扫描器还须审查。'}
        else:
            if not all((args.packet, args.trust, args.action, args.destination)):
                raise ValueError('approval-input-missing')
            result = evaluate(args.root, args.packet, args.trust, args.action, args.destination)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['status'] in {'INVENTORY_ONLY', 'EVIDENCE_GATE_PASS'} else 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, OverflowError, RecursionError):
        print(json.dumps({'status': 'HOLD', 'displayStatus': '禁止公开',
                          'findings': [{'rule': 'invalid-or-unavailable-input'}]}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    sys.exit(main())
