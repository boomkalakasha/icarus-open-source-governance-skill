import base64
import copy
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import final_public_gate as gate
import check_public_upload as upload
from materialize_private_approval import materialize
from package_sources import export
from test_package_sources import synthetic_repo

class PublicUploadTests(unittest.TestCase):
    """All approvals and keys are ephemeral synthetic test protocol data."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source, self.root = self.base / 'source', self.base / 'upload'
        synthetic_repo(self.source)
        self.root.mkdir()
        stage = self.base / 'stage'
        manifest = export(self.source, stage, True)
        manifest['version'] = '1.2.0'
        manifest['artifacts'] = []
        self.assets = ['icarus-open-source-governance.skill', 'icarus-open-source-governance-1.2.0.zip', 'SHA256SUMS.txt']
        for name in self.assets[:2]:
            with zipfile.ZipFile(self.root / name, 'w', zipfile.ZIP_DEFLATED) as archive:
                for item in manifest['stagedFiles']:
                    archive.writestr(item['path'], (stage / item['path']).read_bytes())
            manifest['artifacts'].append({'name': name, 'sha256': gate.file_digest(self.root / name)})
        (self.root / 'SHA256SUMS.txt').write_text('\n'.join(row['sha256'] + '  ' + row['name'] for row in manifest['artifacts']) + '\n')
        (self.root / 'manifest.json').write_bytes(gate.canonical(manifest))
        (self.root / 'release-notes.md').write_text('Synthetic approved release notes.\n')
        self.packet_path, self.trust_path = self.base / 'packet.json', self.base / 'trust.json'
        self.destination = 'https://github.com/example/synthetic/releases/tag/v1.2.0'
        (self.base / 'evidence.txt').write_text('SYNTHETIC TEST ONLY; no organizational authority.')
        self.keys = {role: Ed25519PrivateKey.generate() for role in gate.ROLES}
        self.trust = {'format': gate.FORMAT, 'reviewers': {
            role: {'roles': [role], 'publicKey': base64.b64encode(key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()}
            for role, key in self.keys.items()}, 'forbiddenPatterns': [],
            'tools': {'gitleaks': {'sha256': 'a' * 64, 'version': 'synthetic-test'}}}
        now = datetime.now(timezone.utc)
        self.payload = {
            'format': gate.FORMAT, 'candidate': {}, 'trustSha256': '',
            'operation': {'action': 'release', 'destination': self.destination},
            'origin': 'enterprise', 'initiator': 'synthetic-author', 'jurisdictions': ['synthetic'],
            'issuedAt': (now - timedelta(minutes=1)).isoformat(), 'expiresAt': (now + timedelta(hours=1)).isoformat(),
            'evidence': [{'id': 'fixture', 'path': 'evidence.txt', 'sha256': gate.file_digest(self.base / 'evidence.txt')}],
            'enterpriseAuthorization': ['fixture'],
            'decisions': {topic: {'status': 'cleared', 'rationale': 'SYNTHETIC fixture only', 'evidence': ['fixture']} for topic in gate.TOPICS},
            'coverage': {scope: {'status': 'not-exposed', 'rationale': 'SYNTHETIC fixture only', 'evidence': ['fixture']} for scope in gate.SCOPES},
            'provenance': [], 'nonTextReviews': [], 'contentReviews': [], 'uploadAssets': []}
        self.save()

    def save(self):
        identity, _ = gate.snapshot(self.root)
        _, unknown, observed = gate.check_content(self.root, identity, [])
        self.payload.update(candidate=identity, trustSha256=gate.digest(gate.canonical(self.trust)),
                            uploadAssets=[row for row in identity['files'] if row['path'] in self.assets])
        self.payload['releaseMetadata'] = {'tag': 'v1.2.0', 'title': 'v1.2.0',
                                          'notes': next(row for row in identity['files'] if row['path'] == 'release-notes.md')}
        self.payload['provenance'] = [{'paths': [row['path'] for row in identity['files']], 'source': 'SYNTHETIC',
                                     'owner': 'SYNTHETIC', 'evidence': ['fixture']}]
        self.payload['contentReviews'] = [
            {'location': location, 'sha256': sha, 'rationale': 'SYNTHETIC ONLY', 'evidence': ['fixture']}
            for location, sha in observed.items()]
        self.payload['nonTextReviews'] = [row | {'rationale': 'SYNTHETIC ONLY', 'evidence': ['fixture']} for row in unknown]
        self.resign()

    def resign(self):
        approvals = []
        for role, key in self.keys.items():
            signature = key.sign(gate.canonical({'format': gate.FORMAT, 'reviewer': role, 'role': role, 'payload': self.payload}))
            approvals.append({'reviewer': role, 'role': role, 'signature': base64.b64encode(signature).decode()})
        self.packet_path.write_bytes(gate.canonical({'payload': self.payload, 'approvals': approvals}))
        self.trust_path.write_bytes(gate.canonical(self.trust))

    def run_check(self, assets=None):
        with patch.object(gate, 'run_fixed_tool', return_value={
                'status': 'PASS', 'executableSha256': 'a' * 64, 'version': 'synthetic-test'}):
            return upload.check(self.root, self.source, self.packet_path, self.trust_path, self.destination, assets or self.assets)

    def test_signed_exact_upload_matches_actual_git_blob_members(self):
        self.assertEqual('UPLOAD_GATE_PASS', self.run_check()['status'])

    def test_nested_source_root_cannot_validate_empty_or_partial_archives(self):
        nested = self.source / 'nested'
        nested.mkdir()
        with self.assertRaisesRegex(ValueError, 'actual-git-root'):
            upload.verify_release(self.root, nested, gate.load_json(self.packet_path), self.assets)

    def test_control_changes_during_git_member_checks_block_upload(self):
        original = upload.verify_release
        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            self.trust_path.write_text('{}')
            return result
        with patch.object(upload, 'verify_release', side_effect=changed), self.assertRaisesRegex(ValueError, 'controls-changed'):
            self.run_check()

    def test_control_replacement_between_evidence_and_upload_gates_blocks(self):
        original = gate.evaluate
        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            self.packet_path.write_text('{}')
            return result
        with patch.object(gate, 'evaluate', side_effect=changed), self.assertRaisesRegex(ValueError, 'between-gates'):
            self.run_check()

    def test_extra_upload_asset_is_never_silently_added(self):
        (self.root / 'extra.txt').write_text('SYNTHETIC unreviewed')
        self.assertEqual('HOLD', self.run_check()['status'])

    def test_missing_upload_asset_fails(self):
        with self.assertRaisesRegex(ValueError, 'upload-set-not-approved'):
            self.run_check(self.assets[:2])

    def test_signed_extra_asset_still_cannot_expand_the_fixed_release_scope(self):
        (self.root / 'extra.txt').write_text('Synthetic')
        self.assets.append('extra.txt')
        self.save()
        with self.assertRaisesRegex(ValueError, 'unexpected-upload-assets'):
            self.run_check()

    def test_re_signed_archive_tampering_cannot_change_reviewed_source(self):
        with zipfile.ZipFile(self.root / self.assets[0], 'a') as archive:
            archive.writestr('unreviewed.txt', 'Synthetic additional material')
        manifest = gate.load_json(self.root / 'manifest.json')
        manifest['artifacts'][0]['sha256'] = gate.file_digest(self.root / self.assets[0])
        (self.root / 'manifest.json').write_bytes(gate.canonical(manifest))
        self.save()
        with self.assertRaisesRegex(ValueError, 'member-set-mismatch'):
            self.run_check()

    def test_wrong_source_commit_is_not_a_release_pass(self):
        manifest = gate.load_json(self.root / 'manifest.json')
        manifest['sourceCommit'] = '0' * 40
        (self.root / 'manifest.json').write_bytes(gate.canonical(manifest))
        self.save()
        with self.assertRaisesRegex(ValueError, 'source-commit-mismatch'):
            self.run_check()

    def test_unapproved_release_title_blocks_even_after_valid_signature(self):
        self.payload['releaseMetadata']['title'] = 'Unapproved synthetic title'
        self.resign()
        with self.assertRaisesRegex(ValueError, 'metadata-not-approved'):
            self.run_check()

    def test_release_notes_changed_after_signature_are_held(self):
        (self.root / 'release-notes.md').write_text('Synthetic changed notes')
        self.assertEqual('HOLD', self.run_check()['status'])

    def test_preview_manifest_cannot_be_promoted_by_signature(self):
        manifest = gate.load_json(self.root / 'manifest.json')
        manifest['sourceMode'] = 'tracked-working-tree-preview'
        (self.root / 'manifest.json').write_bytes(gate.canonical(manifest))
        self.save()
        with self.assertRaisesRegex(ValueError, 'fixed-clean-commit'):
            self.run_check()

    def test_real_scanner_and_real_crypto_on_synthetic_fixture(self):
        executable = shutil.which('gitleaks')
        if not executable:
            self.skipTest('Real Gitleaks integration requires a locally provided binary.')
        import subprocess
        version = subprocess.run([executable, 'version'], capture_output=True, text=True, check=True).stdout.strip()
        self.trust['tools']['gitleaks'] = {'version': version, 'sha256': gate.file_digest(Path(executable))}
        self.save()
        result = upload.check(self.root, self.source, self.packet_path, self.trust_path, self.destination, self.assets)
        self.assertEqual('UPLOAD_GATE_PASS', result['status'], result)

class PrivateInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'private'

    def bundle(self, names):
        return json.dumps({'packet': {'payload': {}, 'approvals': []},
                           'evidenceFiles': {name: base64.b64encode(b'SYNTHETIC').decode() for name in names}})

    def test_private_files_are_materialized_only_outside_the_export(self):
        materialize(self.root, self.bundle(['evidence/item.txt']), '{}')
        self.assertEqual(b'SYNTHETIC', (self.root / 'evidence/item.txt').read_bytes())
        self.assertTrue((self.root / 'packet.json').is_file())

    def test_unsafe_or_colliding_names_block_before_creation(self):
        for names in (['../outside'], ['packet.json/x'], ['.'], ['a', 'a/b'], ['a//b'], ['C:/file']):
            with self.subTest(names=names), self.assertRaises(ValueError):
                materialize(self.root, self.bundle(names), '{}')
            self.assertFalse(self.root.exists())

    def test_duplicate_json_keys_are_not_lost_before_verification(self):
        with self.assertRaises(ValueError):
            materialize(self.root, '{"packet":{},"packet":{},"evidenceFiles":{}}', '{}')

    def test_missing_inputs_never_default_to_approval(self):
        with self.assertRaises(ValueError):
            materialize(self.root, '', '')

if __name__ == '__main__':
    unittest.main()
