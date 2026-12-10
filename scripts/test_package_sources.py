import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from package_sources import INCLUDES, export, git

def synthetic_repo(root):
    """Small committed fixture, never an enterprise source or public approval."""
    root.mkdir()
    git(root, 'init', '-q')
    git(root, 'config', 'user.name', 'Synthetic Fixture')
    git(root, 'config', 'user.email', 'fixture@example.invalid')
    git(root, 'config', 'core.autocrlf', 'false')
    for prefix in INCLUDES:
        path = root / (prefix if prefix in INCLUDES[:12] else prefix + '/example.txt')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('1.2.0\n' if prefix == 'VERSION' else 'Synthetic public fixture.\n')
    (root / '.gitignore').write_text('dist/\nscripts/private-ignored.txt\n')
    git(root, 'add', '.')
    git(root, 'commit', '-qm', 'Synthetic fixture only')

class PackageSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / 'source'
        synthetic_repo(self.root)
        self.stage = self.base / 'stage'

    def test_ignored_secret_never_enters_a_clean_release(self):
        (self.root / 'scripts/private-ignored.txt').write_text('SYNTHETIC private material')
        result = export(self.root, self.stage, True)
        self.assertEqual('fixed-commit', result['sourceMode'])
        self.assertFalse((self.stage / 'scripts/private-ignored.txt').exists())
        self.assertEqual(git(self.root, 'rev-parse', 'HEAD').decode().strip(), result['sourceCommit'])

    def test_untracked_file_blocks_release_and_is_excluded_from_preview(self):
        (self.root / 'scripts/not-reviewed.txt').write_text('Synthetic unpublished extra')
        with self.assertRaisesRegex(ValueError, 'clean-reviewed-commit'):
            export(self.root, self.stage, True)
        result = export(self.root, self.stage, False)
        self.assertEqual('dirty', result['sourceTree'])
        self.assertEqual('tracked-working-tree-preview', result['sourceMode'])
        self.assertFalse((self.stage / 'scripts/not-reviewed.txt').exists())

    def test_changed_tracked_file_blocks_release(self):
        (self.root / 'README.md').write_text('Changed after approval')
        with self.assertRaises(ValueError):
            export(self.root, self.stage, True)

    def test_assume_unchanged_cannot_hide_actual_byte_change(self):
        git(self.root, 'update-index', '--assume-unchanged', 'README.md')
        (self.root / 'README.md').write_text('Synthetic changed bytes')
        with self.assertRaisesRegex(ValueError, 'differs-from-reviewed'):
            export(self.root, self.stage, True)

    def test_plain_directory_cannot_claim_a_git_commit(self):
        plain = self.base / 'plain'
        plain.mkdir()
        with self.assertRaises(ValueError):
            export(plain, self.stage, True)

    def test_subdirectory_cannot_claim_the_outer_repository(self):
        with self.assertRaisesRegex(ValueError, 'git-toplevel'):
            export(self.root / 'scripts', self.stage, True)

    def test_tracked_symlink_blocks_without_reading_target(self):
        oid = subprocess.run(
            ['git', '-C', str(self.root), 'hash-object', '-w', '--stdin'],
            input=b'../outside.txt',
            capture_output=True,
            check=True,
        ).stdout.decode().strip()
        git(self.root, 'update-index', '--add', '--cacheinfo', '120000,' + oid + ',scripts/link.txt')
        git(self.root, 'commit', '-qm', 'Synthetic link fixture')
        with self.assertRaises(ValueError):
            export(self.root, self.stage, True)

    def test_source_manifest_matches_every_exported_byte(self):
        result = export(self.root, self.stage, True)
        import hashlib
        for row in result['stagedFiles']:
            self.assertEqual(row['sha256'], hashlib.sha256((self.stage / row['path']).read_bytes()).hexdigest())
            self.assertEqual(git(self.root, 'show', 'HEAD:' + row['path']), (self.stage / row['path']).read_bytes())

if __name__ == '__main__':
    unittest.main()
