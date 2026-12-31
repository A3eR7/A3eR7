"""Integration tests with disposable clones. Only local Git transport is allowed."""

import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

PUBLISH = Path(__file__).resolve().parents[1] / "scripts" / "publish_profile.sh"
ORIGINAL = '<svg xmlns="http://www.w3.org/2000/svg"><title>previous</title></svg>'
UPDATED = ORIGINAL.replace("previous", "generated")


class PublishTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.remote = root / "origin.git"
        self.other = root / "other"
        self.worker = root / "worker"
        self.artifact = root / "artifact"
        self.artifact.mkdir()
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file", "OTHER": str(self.other),
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
        }
        self.git(root, "init", "--bare", "-b", "main", self.remote)
        self.git(root, "clone", self.remote, self.other)
        (self.other / "assets").mkdir()
        for name in ("analytics.svg", "repositories.svg", "snake.svg"):
            (self.other / "assets" / name).write_text(ORIGINAL)
            (self.artifact / name).write_text(ORIGINAL)
        self.git(self.other, "add", "assets")
        self.base = self.advance("README.md", "old")
        self.git(root, "clone", self.remote, self.worker)

    def git(self, cwd, *args):
        return subprocess.check_output(
            ["git", *args], cwd=cwd, env=self.env, text=True, stderr=subprocess.PIPE,
        ).strip()

    def advance(self, filename, content):
        path = self.other / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        self.git(self.other, "add", filename)
        self.git(self.other, "commit", "-m", "other change")
        self.git(self.other, "push", "origin", "HEAD:main")
        return self.git(self.other, "rev-parse", "HEAD")

    def publish(self, success=True):
        result = subprocess.run(
            ["bash", PUBLISH, self.base, self.artifact], cwd=self.worker, env=self.env,
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_noop(self):
        self.assertIn("No changes", self.publish())
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), self.base)

    def test_invalid_download_cannot_reach_main(self):
        (self.artifact / "repositories.svg").write_text("<html/>")
        self.publish(success=False)
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), self.base)

    def test_unrelated_change_is_kept_and_index_is_untouched(self):
        tip = self.advance("README.md", "human edit")
        (self.worker / "README.md").write_text("staged local edit")
        self.git(self.worker, "add", "README.md")
        (self.worker / "README.md").write_text("unstaged local edit")
        (self.artifact / "analytics.svg").write_text(UPDATED)
        (self.artifact / "unexpected.txt").write_text("ignore")
        self.publish()
        self.assertEqual(self.git(self.remote, "rev-parse", "main^"), tip)
        self.assertEqual(self.git(self.remote, "show", "main:README.md"), "human edit")
        self.assertEqual(self.git(self.remote, "diff", "--name-only", tip, "main"), "assets/analytics.svg")
        self.assertEqual(self.git(self.worker, "show", ":README.md"), "staged local edit")
        self.assertEqual((self.worker / "README.md").read_text(), "unstaged local edit")

    def test_changed_generator_blocks_publication(self):
        tip = self.advance("scripts/generate_stats.py", "# changed")
        (self.artifact / "analytics.svg").write_text(UPDATED)
        self.assertIn("Skipping stale output", self.publish())
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), tip)

    def install_race(self, filename, repeat=False):
        # The second clone advances main between our fetch and the first push.
        hook = self.worker / ".git/hooks/pre-push"
        hook.write_text(f"""#!/bin/bash
set -eu
unset $(git rev-parse --local-env-vars)
cd "$OTHER"
if [[ ! -e raced || {int(repeat)} == 1 ]]; then
    touch raced
    echo concurrent > {filename}
    git add -- {filename}
    git commit --allow-empty -qm concurrent
    git push -q origin HEAD:main
fi
""")
        hook.chmod(0o755)

    def test_non_fast_forward_retries_on_new_tip(self):
        self.install_race("README.md")
        (self.artifact / "repositories.svg").write_text(UPDATED)
        self.publish()
        self.assertEqual(self.git(self.remote, "rev-list", "--count", "main"), "3")
        self.assertEqual(self.git(self.remote, "show", "main:README.md"), "concurrent")
        self.assertEqual(self.git(self.remote, "show", "main:assets/repositories.svg"), UPDATED)

    def test_racing_asset_edit_is_never_overwritten(self):
        self.install_race("assets/analytics.svg")
        (self.artifact / "analytics.svg").write_text(UPDATED)
        self.assertIn("Skipping stale output", self.publish())
        self.assertEqual(self.git(self.remote, "rev-list", "--count", "main"), "2")
        self.assertEqual(self.git(self.remote, "show", "main:assets/analytics.svg"), "concurrent")

    def test_repeated_races_stop_after_three_attempts(self):
        self.install_race("README.md", repeat=True)
        (self.artifact / "analytics.svg").write_text(UPDATED)
        self.assertIn("after three attempts", self.publish(success=False))
        self.assertEqual(self.git(self.remote, "rev-list", "--count", "main"), "4")
        self.assertEqual(self.git(self.remote, "show", "main:assets/analytics.svg"), ORIGINAL)

    def test_push_denied_without_tip_change_fails(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        (self.artifact / "analytics.svg").write_text(UPDATED)
        self.assertIn("Check write permissions", self.publish(success=False))
        self.assertEqual(self.git(self.remote, "rev-parse", "main"), self.base)


if __name__ == "__main__":
    unittest.main()
