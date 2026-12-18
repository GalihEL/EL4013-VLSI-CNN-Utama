import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluate_export import _native_stress_pairs, encode_hex_text, load_pair_fixture
from verify_golden_exports import verify_manifest


class CanonicalGoldenEncodingTests(unittest.TestCase):
    def test_signed_words_are_flattened_twos_complement_with_lf(self):
        values = np.array([-128, -1, 0, 127], dtype=np.int8).reshape(2, 2)

        self.assertEqual(encode_hex_text(values, 8), b"80\nff\n00\n7f\n")

    def test_int32_words_keep_signed_twos_complement_width(self):
        values = np.array([-2147483648, -1, 0, 2147483647], dtype=np.int32)

        self.assertEqual(
            encode_hex_text(values, 32),
            b"80000000\nffffffff\n00000000\n7fffffff\n",
        )


class PairedFixtureValidationTests(unittest.TestCase):
    def test_fixture_rejects_missing_mode_array(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing.npz"
            np.savez(
                path,
                clean=np.zeros((20, 64, 64), dtype=np.uint8),
                noisy=np.zeros((20, 64, 64), dtype=np.uint8),
            )

            with self.assertRaisesRegex(ValueError, "blur"):
                load_pair_fixture(path)

    def test_fixture_rejects_undersized_pairs(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "undersized.npz"
            np.savez(
                path,
                clean=np.zeros((19, 64, 64), dtype=np.uint8),
                noisy=np.zeros((19, 64, 64), dtype=np.uint8),
                blur=np.zeros((19, 64, 64), dtype=np.uint8),
            )

            with self.assertRaisesRegex(ValueError, "at least 20"):
                load_pair_fixture(path)

    def test_fixture_rejects_non_byte_targets_without_coercion(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "float.npz"
            np.savez(
                path,
                clean=np.zeros((20, 64, 64), dtype=np.float32),
                noisy=np.zeros((20, 64, 64), dtype=np.uint8),
                blur=np.zeros((20, 64, 64), dtype=np.uint8),
            )

            with self.assertRaisesRegex(ValueError, "uint8"):
                load_pair_fixture(path)

    def test_independent_manifest_verifier_detects_corrupted_word(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload_path = root / "golden" / "sample.hex"
            payload_path.parent.mkdir()
            payload_path.write_bytes(b"80\n")
            manifest = {
                "schema_version": 1,
                "files": [
                    {
                        "path": "golden/sample.hex",
                        "sha256": hashlib.sha256(b"80\n").hexdigest(),
                        "word_width_bits": 8,
                        "word_count": 1,
                        "shape": [1],
                        "layout": "C-order",
                    }
                ],
            }
            manifest_path = root / "golden_checksums.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            self.assertEqual(verify_manifest(root), [])
            payload_path.write_bytes(b"81\n")
            self.assertIn("SHA-256 mismatch", verify_manifest(root)[0])


class NativeStressAssetTests(unittest.TestCase):
    def test_native_stress_uses_installed_pngs_without_fetch_capable_accessors(self):
        with (
            patch("evaluate_export.data.astronaut", side_effect=AssertionError("fetch accessor used")),
            patch("evaluate_export.data.camera", side_effect=AssertionError("fetch accessor used")),
            patch("evaluate_export.data.chelsea", side_effect=AssertionError("fetch accessor used")),
        ):
            metadata, pairs = _native_stress_pairs()

        self.assertEqual(
            [item["source_file"] for item in metadata],
            ["astronaut.png", "camera.png", "chelsea.png"],
        )
        self.assertEqual(pairs["clean"].shape, (3, 128, 128))

    def test_missing_native_png_fails_with_its_path(self):
        with tempfile.TemporaryDirectory() as temp:
            asset_dir = Path(temp)
            missing = asset_dir / "astronaut.png"

            with self.assertRaises(ValueError) as raised:
                _native_stress_pairs(asset_directory=asset_dir)

        self.assertIn(str(missing), str(raised.exception))

    def test_corrupt_native_png_fails_with_its_path(self):
        with tempfile.TemporaryDirectory() as temp:
            asset_dir = Path(temp)
            corrupt = asset_dir / "astronaut.png"
            corrupt.write_bytes(b"not a PNG image")

            with self.assertRaises(ValueError) as raised:
                _native_stress_pairs(asset_directory=asset_dir)

        self.assertIn(str(corrupt), str(raised.exception))
        self.assertIn("SHA-256 mismatch", str(raised.exception))


class EvaluatorCliNegativeTests(unittest.TestCase):
    def run_cli(self, pair_fixture: Path, output_dir: Path) -> subprocess.CompletedProcess:
        script = Path(__file__).resolve().parents[1] / "evaluate_export.py"
        return subprocess.run(
            [
                sys.executable,
                "-P",
                "-B",
                str(script),
                "--pair-fixture",
                str(pair_fixture),
                "--checkpoint-dir",
                str(output_dir / "missing-checkpoints"),
                "--output-dir",
                str(output_dir / "output"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_rejects_missing_fixture_with_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = self.run_cli(root / "missing.npz", root)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot read paired byte fixture", result.stderr)
            self.assertIn("missing.npz", result.stderr)

    def test_cli_rejects_undersized_fixture_before_loading_checkpoints(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = root / "undersized.npz"
            np.savez(
                fixture,
                clean=np.zeros((19, 64, 64), dtype=np.uint8),
                noisy=np.zeros((19, 64, 64), dtype=np.uint8),
                blur=np.zeros((19, 64, 64), dtype=np.uint8),
            )

            result = self.run_cli(fixture, root)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("at least 20 complete pairs", result.stderr)


class GoldenManifestCliTests(unittest.TestCase):
    def test_cli_detects_corrupted_export_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "golden" / "sample.hex"
            payload.parent.mkdir()
            original = b"80\n"
            payload.write_bytes(original)
            manifest = {
                "schema_version": 1,
                "files": [
                    {
                        "path": "golden/sample.hex",
                        "sha256": hashlib.sha256(original).hexdigest(),
                        "word_width_bits": 8,
                        "word_count": 1,
                        "shape": [1],
                        "layout": "C-order",
                    }
                ],
            }
            (root / "golden_checksums.json").write_text(
                json.dumps(manifest),
                encoding="utf-8",
            )
            script = Path(__file__).resolve().parents[1] / "verify_golden_exports.py"

            valid = subprocess.run(
                [sys.executable, "-P", "-B", str(script), "--root", str(root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(valid.returncode, 0, valid.stderr)

            payload.write_bytes(b"81\n")
            corrupted = subprocess.run(
                [sys.executable, "-P", "-B", str(script), "--root", str(root)],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertNotEqual(corrupted.returncode, 0)
            self.assertIn("SHA-256 mismatch", corrupted.stderr)


if __name__ == "__main__":
    unittest.main()
