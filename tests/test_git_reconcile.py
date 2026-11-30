"""Exercise concurrent Registry writes against a temporary bare Git remote."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASH = os.environ.get("CMC_TEST_BASH") or shutil.which("bash")
RELEASE_STUB = """
import os
import sys
import time
from pathlib import Path

command = sys.argv[1]
tag = sys.argv[sys.argv.index("--tag") + 1]
registry = Path("registry/records")
ids = set(registry.read_text().splitlines())
if command == "reconcile":
    if not ids:
        barrier = Path(os.environ["CMC_TEST_BARRIER"])
        (barrier / tag.split("/")[1]).touch()
        for _ in range(200):
            if len(list(barrier.iterdir())) == 2:
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("Concurrent test workers did not rendezvous")
    ids.add(tag)
    registry.write_text("\\n".join(sorted(ids)) + "\\n")
elif command == "audit":
    assert tag in ids
else:
    raise AssertionError(command)
"""
GH_STUB = """#!/usr/bin/env bash
case "$1 $2" in
    'pr list') echo 'https://example.invalid/registry-pr' ;;
    'pr merge') exit 0 ;;
    *) exit 1 ;;
esac
"""


@unittest.skipUnless(BASH and shutil.which("git"), "requires Git and Bash")
class GitReconciliationTests(unittest.TestCase):
    def git(self, cwd, *args):
        return subprocess.check_output(["git", *args], cwd=cwd, text=True,
                                       stderr=subprocess.STDOUT, timeout=20).strip()

    def run_race(self, mode, expected_ref):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            seed = root / "seed"
            seed.mkdir()
            self.git(seed, "init", "-b", "main")
            self.git(seed, "config", "user.name", "Test")
            self.git(seed, "config", "user.email", "test@example.invalid")
            (seed / "scripts").mkdir()
            (seed / "registry").mkdir()
            shutil.copyfile(ROOT / "scripts" / "reconcile.sh", seed / "scripts" / "reconcile.sh")
            (seed / "scripts" / "release.py").write_text(RELEASE_STUB, encoding="utf-8")
            (seed / "registry" / "records").touch()
            self.git(seed, "add", ".")
            self.git(seed, "commit", "-m", "Fixture")
            tags = [f"plugin/{pid}/v1.0.0" for pid in ("first-plugin", "second-plugin")]
            for tag in tags:
                self.git(seed, "tag", tag)
            self.git(root, "clone", "--bare", str(seed), str(root / "origin.git"))

            tools = root / "bin"
            tools.mkdir()
            gh = tools / "gh"
            gh.write_text(GH_STUB, encoding="utf-8", newline="\n")
            gh.chmod(0o755)
            barrier = root / "barrier"
            barrier.mkdir()
            processes = []
            try:
                for i, tag in enumerate(tags):
                    checkout = root / f"job-{i}"
                    self.git(root, "clone", str(root / "origin.git"), str(checkout))
                    env = {**os.environ, "TAG": tag, "DEFAULT_BRANCH": "main",
                           "REGISTRY_MODE": mode, "REPAIR": "false", "CMC_TEST_BARRIER": str(barrier),
                           "PATH": os.pathsep.join((str(tools), str(Path(sys.executable).parent),
                                                   os.environ["PATH"]))}
                    processes.append(subprocess.Popen(
                        [BASH, "scripts/reconcile.sh"], cwd=checkout, env=env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
                for process in processes:
                    output, _ = process.communicate(timeout=40)
                    self.assertEqual(process.returncode, 0, output)
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()
            result = self.git(root / "origin.git", "show", f"{expected_ref}:registry/records")
            self.assertEqual(result.splitlines(), tags)

    def test_overlapping_direct_pushes_preserve_both_releases(self):
        self.run_race("direct", "main")

    def test_overlapping_pr_pushes_preserve_both_releases(self):
        self.run_race("pr", "registry/pending")


if __name__ == "__main__":
    unittest.main()
