import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFY_SCRIPT = REPO_ROOT / "scripts" / "verify.ps1"


class VerifyPrerequisiteTests(unittest.TestCase):
    def run_verifier(self, gate: str, checkpoint_dir: str) -> subprocess.CompletedProcess:
        pwsh = shutil.which("pwsh")
        if pwsh is None:
            self.fail("PowerShell 7 (pwsh) is required for verifier tests")
        environment = os.environ.copy()
        environment["VLSI_CNN_CHECKPOINT_DIR"] = checkpoint_dir
        return subprocess.run(
            [
                pwsh,
                "-NoProfile",
                "-File",
                str(VERIFY_SCRIPT),
                "-Gate",
                gate,
            ],
            cwd=REPO_ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_model_selector_fails_closed_without_checkpoint_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = str(Path(temp) / "not-provisioned")
            result = self.run_verifier("Model", missing)

        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("checkpoint", output.lower())
        self.assertNotIn("[legacy]", output.lower())

    def test_default_fails_prerequisite_check_before_running_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = str(Path(temp) / "not-provisioned")
            result = self.run_verifier("All", missing)

        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("checkpoint", output.lower())
        self.assertNotIn("[legacy]", output.lower())

    def test_default_requires_both_checkpoint_roles_before_running_legacy(self):
        with tempfile.TemporaryDirectory() as temp:
            checkpoint_dir = Path(temp)
            (checkpoint_dir / "mode0_denoise.pt").write_bytes(b"local placeholder")
            result = self.run_verifier("All", str(checkpoint_dir))

        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("mode1_deblur.pt", output)
        self.assertNotIn("[legacy]", output.lower())

    def test_invalid_selector_does_not_run_the_default_suite(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = str(Path(temp) / "not-provisioned")
            result = self.run_verifier("Bogus", missing)

        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertNotIn("[legacy]", output.lower())
        self.assertNotIn("[model evaluator/exporter]", output.lower())


if __name__ == "__main__":
    unittest.main()
