import base64
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import final_public_gate as gate


class FinalPublicGateTests(unittest.TestCase):
    """All keys, authorizations and targets here are synthetic; never real approvals."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'export'
        self.root.mkdir()
        (self.root / 'README.md').write_text('Synthetic public example.\n', encoding='utf-8')
        self.packet_path, self.trust_path = self.base / 'packet.json', self.base / 'trust.json'
        self.now = datetime.now(timezone.utc)
        self.keys = {role: Ed25519PrivateKey.generate() for role in gate.ROLES}
        self.trust = {'format': gate.FORMAT, 'reviewers': {
            role: {'roles': [role], 'publicKey': base64.b64encode(key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode('ascii')}
            for role, key in self.keys.items()}, 'forbiddenPatterns': [],
            'tools': {'gitleaks': {'sha256': 'a' * 64, 'version': 'synthetic-test'}}}
        # Synthetic protocol tests never claim that this is a real tool approval.
        self.tool_patch = patch.object(gate, 'run_fixed_tool', return_value={
            'name': 'gitleaks', 'status': 'PASS', 'version': 'synthetic-test',
            'executableSha256': 'a' * 64})
        self.tool_patch.start()
        self.addCleanup(self.tool_patch.stop)
        (self.base / 'synthetic-decision.txt').write_text('SYNTHETIC TEST ONLY; no legal authority.\n', encoding='utf-8')
        self.payload = {
            'format': gate.FORMAT, 'candidate': gate.snapshot(self.root)[0],
            'trustSha256': gate.digest(gate.canonical(self.trust)),
            'operation': {'action': 'public-push', 'destination': 'https://github.com/example/synthetic'},
            'origin': 'enterprise', 'jurisdictions': ['synthetic-jurisdiction'], 'initiator': 'author',
            'issuedAt': (self.now - timedelta(minutes=1)).isoformat(),
            'expiresAt': (self.now + timedelta(hours=1)).isoformat(),
            'evidence': [{'id': 'synthetic', 'path': 'synthetic-decision.txt',
                          'sha256': gate.file_digest(self.base / 'synthetic-decision.txt')}],
            'enterpriseAuthorization': ['synthetic'],
            'decisions': {topic: {'status': 'cleared', 'rationale': 'Synthetic reviewed decision.',
                                 'evidence': ['synthetic']} for topic in gate.TOPICS},
            'coverage': {scope: {'status': 'not-exposed', 'rationale': 'Synthetic export has no such surface.',
                                'evidence': ['synthetic']} for scope in gate.SCOPES},
            'provenance': [{'paths': ['README.md'], 'source': 'synthetic-authored',
                            'owner': 'synthetic-owner', 'evidence': ['synthetic']}],
            'nonTextReviews': [], 'contentReviews': []}
        self.refresh()

    def sign(self):
        approvals = []
        for role, key in self.keys.items():
            message = {'format': gate.FORMAT, 'reviewer': role, 'role': role, 'payload': self.payload}
            approvals.append({'reviewer': role, 'role': role,
                              'signature': base64.b64encode(key.sign(gate.canonical(message))).decode('ascii')})
        return {'payload': copy.deepcopy(self.payload), 'approvals': approvals}

    def run_gate(self, packet=None):
        self.packet_path.write_bytes(gate.canonical(packet if packet is not None else self.sign()))
        self.trust_path.write_bytes(gate.canonical(self.trust))
        return gate.evaluate(self.root, self.packet_path, self.trust_path,
                             'public-push', 'https://github.com/example/synthetic', self.now)

    def refresh(self):
        self.payload['candidate'] = gate.snapshot(self.root)[0]
        self.payload['provenance'][0]['paths'] = [x['path'] for x in self.payload['candidate']['files']]
        _, _, observed = gate.check_content(self.root, self.payload['candidate'], [])
        self.payload['contentReviews'] = [
            {'location': location, 'sha256': sha, 'evidence': ['synthetic'],
             'rationale': 'SYNTHETIC ONLY: test review, never real authorization.'}
            for location, sha in observed.items()]

    def held(self, rule, packet=None):
        result = self.run_gate(packet)
        self.assertEqual('HOLD', result['status'])
        self.assertIn(rule, [x['rule'] for x in result['findings']])

    def test_exact_signed_synthetic_export_passes(self):
        self.assertEqual('EVIDENCE_GATE_PASS', self.run_gate()['status'])

    def test_private_controls_cannot_change_while_the_tool_is_running(self):
        for kind in ('evidence', 'packet', 'trust'):
            with self.subTest(kind=kind):
                def mutate(*args, **kwargs):
                    target = {'evidence': self.base / 'synthetic-decision.txt',
                              'packet': self.packet_path, 'trust': self.trust_path}[kind]
                    target.write_text('SYNTHETIC changed control')
                    return {'status': 'PASS', 'version': 'synthetic-test', 'executableSha256': 'a' * 64}
                with patch.object(gate, 'run_fixed_tool', side_effect=mutate):
                    self.held('private-control-changed-during-check')
                (self.base / 'synthetic-decision.txt').write_text('SYNTHETIC TEST ONLY; no legal authority.\n', encoding='utf-8')

    def test_approval_cannot_expire_while_the_tool_is_running(self):
        self.payload['expiresAt'] = (self.now + timedelta(milliseconds=10)).isoformat()
        import time
        def delayed(*args, **kwargs):
            time.sleep(0.03)
            return {'status': 'PASS', 'version': 'synthetic-test', 'executableSha256': 'a' * 64}
        with patch.object(gate, 'run_fixed_tool', side_effect=delayed):
            self.held('approval-expired-during-check')

    def test_business_prose_without_item_review_cannot_be_auto_cleared(self):
        (self.root / 'business.txt').write_text('Synthetic customer pricing and unpublished workflow.', encoding='utf-8')
        self.refresh()
        self.payload['contentReviews'] = [row for row in self.payload['contentReviews']
                                          if row['location'] != 'business.txt']
        self.held('content-review-missing-or-changed')

    def test_content_review_digest_cannot_be_borrowed_from_other_content(self):
        self.payload['contentReviews'][0]['sha256'] = '0' * 64
        self.held('content-review-missing-or-changed')

    def test_missing_required_scanner_is_not_a_signed_pass(self):
        with patch.object(gate, 'run_fixed_tool', return_value={'status': 'UNAVAILABLE'}):
            self.held('required-scanner-unavailable-failed-or-untrusted')

    def test_changed_required_scanner_binary_is_not_a_pass(self):
        with patch.object(gate, 'run_fixed_tool', return_value={
                'status': 'PASS', 'version': 'synthetic-test', 'executableSha256': 'b' * 64}):
            self.held('required-scanner-unavailable-failed-or-untrusted')

    def test_missing_trusted_scanner_policy_is_not_default_approved(self):
        self.trust['tools'] = {}
        self.payload['trustSha256'] = gate.digest(gate.canonical(self.trust))
        self.held('trusted-scanner-policy-missing')

    def test_json_credentials_in_conf_are_scanned(self):
        key = 'api_' + chr(92) + 'u006bey'
        (self.root / 'settings.conf').write_text('{"' + key + '":"' + 'SYNTHETIC_' + 'ONLY_1234567890"}')
        self.refresh()
        self.held('generic-secret-assignment')

    def test_unsigned_self_claim_approved_is_not_permission(self):
        self.held('independent-reviews-missing', {'payload': self.payload, 'approvals': []})

    def test_signature_cannot_be_replayed_on_changed_destination(self):
        packet = self.sign()
        packet['payload']['operation']['destination'] = 'https://github.com/example/other'
        self.held('invalid-review-signature', packet)

    def test_missing_enterprise_permission_holds(self):
        self.payload['enterpriseAuthorization'] = []
        self.held('enterprise-authorization-missing')

    def test_missing_confidentiality_decision_holds(self):
        del self.payload['decisions']['confidentiality']
        self.held('legal-topic-coverage-missing')

    def test_rights_cannot_be_not_applicable_for_enterprise(self):
        self.payload['decisions']['ownership']['status'] = 'not-applicable'
        self.held('enterprise-rights-not-cleared')

    def test_secret_json_still_holds_despite_signatures(self):
        (self.root / 'config.json').write_text(json.dumps({'api_' + 'key': 'SYNTHETIC_' + 'ONLY_1234567890'}), encoding='utf-8')
        self.refresh()
        self.held('generic-secret-assignment')

    def test_utf16_private_address_is_scanned(self):
        (self.root / 'config.txt').write_text('host=192.' + '168.40.23', encoding='utf-16')
        self.refresh()
        self.held('private-ipv4')

    def test_json_escaped_key_is_scanned(self):
        encoded = json.dumps({'api_' + 'key': 'SYNTHETIC_' + 'ONLY_1234567890'}).replace('api_key', 'api_\\u006bey')
        (self.root / 'config.json').write_text(encoded, encoding='utf-8')
        self.refresh()
        self.held('generic-secret-assignment')

    def test_nul_text_is_not_silent_pass(self):
        (self.root / 'unknown.bin').write_bytes(b'\x00private material')
        self.refresh()
        self.held('unscanned-content-needs-review')

    def test_oversize_file_cannot_be_manually_waived(self):
        (self.root / 'large.txt').write_bytes(b'a' * (gate.MAX_BYTES + 1))
        self.refresh()
        self.held('scan-resource-limit')

    def test_added_ignored_file_invalidates_candidate(self):
        (self.root / '.gitignore').write_text('private.json', encoding='utf-8')
        (self.root / 'private.json').write_text('Hidden file', encoding='utf-8')
        self.held('candidate-changed')

    def test_deleted_file_invalidates_candidate(self):
        (self.root / 'README.md').unlink()
        self.held('candidate-changed')

    def test_changed_private_grant_invalidates_approval(self):
        (self.base / 'synthetic-decision.txt').write_text('changed', encoding='utf-8')
        self.held('evidence-changed')

    def test_expired_approval_holds(self):
        self.payload['expiresAt'] = (self.now - timedelta(seconds=1)).isoformat()
        self.held('approval-expired-or-future')

    def test_unknown_review_key_holds(self):
        packet = self.sign()
        packet['approvals'][0]['reviewer'] = 'unknown'
        self.held('untrusted-reviewer-or-role', packet)

    def test_same_initiator_cannot_approve(self):
        self.payload['initiator'] = 'legal'
        self.held('self-approval')

    def test_pending_scope_never_passes(self):
        self.payload['coverage']['git-history']['status'] = 'pending'
        self.held('scope-unresolved')

    def test_missing_scope_never_passes(self):
        del self.payload['coverage']['host-metadata']
        self.held('publication-scope-coverage-missing')

    def test_uncovered_file_owner_holds(self):
        self.payload['provenance'][0]['paths'] = []
        self.held('file-rights-inventory-mismatch')

    def test_existing_git_history_is_explicitly_unsupported(self):
        (self.root / '.git').mkdir()
        self.held('history-outside-export-scope')

    def test_archive_secret_is_scanned_without_extraction(self):
        with zipfile.ZipFile(self.root / 'artifact.zip', 'w') as z:
            z.writestr('config.json', json.dumps({'to' + 'ken': 'SYNTHETIC_' + 'ONLY_1234567890'}))
        self.refresh()
        self.held('generic-secret-assignment')

    def test_archive_path_traversal_holds(self):
        with zipfile.ZipFile(self.root / 'artifact.zip', 'w') as z:
            z.writestr('../outside.txt', 'safe content')
        self.refresh()
        self.held('archive-not-fully-scanned')

    def test_archive_duplicate_members_hold(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(self.root / 'artifact.zip', 'w') as z:
                z.writestr('a.txt', 'first')
                z.writestr('a.txt', 'second')
        self.refresh()
        self.held('archive-not-fully-scanned')

    def test_three_aliases_of_one_public_key_do_not_count_as_three_reviewers(self):
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
        key = self.keys['rights']
        encoded = self.trust['reviewers']['rights']['publicKey']
        position = alphabet.index(encoded[-2])
        for index, role in enumerate(sorted(gate.ROLES)):
            self.keys[role] = key
            self.trust['reviewers'][role]['publicKey'] = encoded[:-2] + alphabet[(position & ~3) + index] + '='
        self.payload['trustSha256'] = gate.digest(gate.canonical(self.trust))
        self.held('reviewer-key-reused')

    def test_zip_metadata_prefix_and_tail_cannot_hide_content(self):
        secret = ('token=' + 'SYNTHETIC_' + 'ONLY_1234567890').encode()
        for variant in ['archive-comment', 'member-comment', 'extra', 'prefix', 'tail', 'directory-data']:
            with self.subTest(variant=variant):
                path = self.root / 'artifact.zip'
                with zipfile.ZipFile(path, 'w') as z:
                    info = zipfile.ZipInfo('payload.txt')
                    if variant == 'member-comment':
                        info.comment = secret
                    if variant == 'extra':
                        info.extra = b'\x99\x99' + len(secret).to_bytes(2, 'little') + secret
                    z.writestr(info, 'ordinary content')
                    if variant == 'archive-comment':
                        z.comment = secret
                    if variant == 'directory-data':
                        z.writestr('folder/', secret)
                if variant == 'prefix':
                    path.write_bytes(secret + path.read_bytes())
                if variant == 'tail':
                    path.write_bytes(path.read_bytes() + secret)
                self.refresh()
                self.held('archive-not-fully-scanned')

    def test_normalized_archive_duplicate_name_holds(self):
        with zipfile.ZipFile(self.root / 'artifact.zip', 'w') as z:
            z.writestr('payload.txt', 'one')
            z.writestr('./payload.txt', 'two')
        self.refresh()
        self.held('archive-not-fully-scanned')

    def test_case_variant_git_directory_is_not_ignored(self):
        (self.root / '.GIT').mkdir()
        self.held('history-outside-export-scope')

    def test_secret_marker_in_archive_filename_holds(self):
        with zipfile.ZipFile(self.root / 'artifact.zip', 'w') as z:
            z.writestr('account.customer.' + 'internal.txt', 'ordinary content')
        self.refresh()
        self.held('private-domain')

    def test_unsupported_archive_cannot_be_waived_as_binary(self):
        (self.root / 'artifact.tar').write_bytes(b'not parsed')
        self.refresh()
        self.payload['nonTextReviews'] = [{'location': 'artifact.tar', 'sha256': gate.file_digest(self.root / 'artifact.tar'),
                                          'rationale': 'Synthetic declaration.', 'evidence': ['synthetic']}]
        self.held('unsupported-archive-format')

    def test_secret_marker_in_root_filename_holds(self):
        (self.root / ('account.customer.' + 'internal.txt')).write_text('ordinary content', encoding='utf-8')
        self.refresh()
        self.held('private-domain')

    def test_directory_with_forged_zero_plain_size_cannot_hide_stored_bytes(self):
        import struct
        path = self.root / 'artifact.zip'
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('folder/', 'synthetic hidden bytes')
        raw = bytearray(path.read_bytes())
        central = raw.index(b'PK\x01\x02')
        struct.pack_into('<I', raw, 14, 0)
        struct.pack_into('<I', raw, 22, 0)
        struct.pack_into('<I', raw, central + 16, 0)
        struct.pack_into('<I', raw, central + 24, 0)
        path.write_bytes(raw)
        self.refresh()
        self.held('archive-not-fully-scanned')

    def test_binary_needs_exact_item_evidence_and_signatures(self):
        (self.root / 'image.bin').write_bytes(b'\xff\x00\x99')
        self.refresh()
        self.payload['nonTextReviews'] = [{'location': 'image.bin', 'sha256': gate.file_digest(self.root / 'image.bin'),
                                          'rationale': 'Synthetic manual review only.', 'evidence': ['synthetic']}]
        self.assertEqual('EVIDENCE_GATE_PASS', self.run_gate()['status'])

    def test_cli_missing_input_fails_closed_without_traceback(self):
        result = subprocess.run([sys.executable, str(Path(gate.__file__)), '--root', str(self.root)],
                                capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(2, result.returncode)
        self.assertEqual('HOLD', json.loads(result.stdout)['status'])
        self.assertNotIn('Traceback', result.stderr)

    def test_duplicate_json_key_is_rejected(self):
        self.packet_path.write_text('{"payload":{},"payload":{}}', encoding='utf-8')
        with self.assertRaises(ValueError):
            gate.load_json(self.packet_path)


if __name__ == '__main__':
    unittest.main()
