import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("rustc"), "needs a Rust compiler")
class Proposal(unittest.TestCase):
    def test_the_rust_reference_passes_its_own_tests(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            out = Path(folder) / "payout.exe"
            subprocess.run(["rustc", "--edition", "2024", "--test", "-O", "-o", str(out), "proposal/payout.rs"], check=True, capture_output=True, cwd=Path(__file__).parents[1])
            done = subprocess.run([str(out)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertIn("2 passed", done.stdout)
