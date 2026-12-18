import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trained_checkpoint import CheckpointValidationError, load_trained_models


STATE_SHAPES = {
    "conv1.weight": (8, 1, 3, 3),
    "conv1.bias": (8,),
    "conv2.weight": (8, 8, 3, 3),
    "conv2.bias": (8,),
    "conv3.weight": (1, 8, 3, 3),
    "conv3.bias": (1,),
}
BANK_COUNTS = {"w1": 72, "b1": 8, "w2": 576, "b2": 8, "w3": 72, "b3": 1}
MODE_PREFIXES = {0: "mode0_denoise", 1: "mode1_deblur"}


class CheckpointValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.checkpoints = self.root / "checkpoints"
        self.banks = self.root / "trained"
        self.checkpoints.mkdir()
        self.banks.mkdir()
        (self.banks / "quant_params.json").write_text(
            json.dumps(
                {
                    "img_size": 64,
                    "channels": [1, 8, 8, 1],
                    "kernel_size": 3,
                    "padding": "same_zero_pad_1",
                    "residual_skip_conv3": True,
                    "input_offset": -128,
                    "shift": 7,
                    "rounding": "round_half_up_add_64_rshift_7",
                    "dataset": "Flowers102_grayscale_64x64",
                }
            ),
            encoding="utf-8",
        )
        for mode, prefix in MODE_PREFIXES.items():
            state = {
                name: torch.zeros(shape, dtype=torch.float32)
                for name, shape in STATE_SHAPES.items()
            }
            torch.save(state, self.checkpoints / f"{prefix}.pt")
            for bank, count in BANK_COUNTS.items():
                bits = 32 if bank.startswith("b") else 8
                word = "00000000" if bits == 32 else "00"
                content = (word + "\n") * count
                for extension in (".hex", ".mem"):
                    (self.banks / f"{prefix}_{bank}{extension}").write_text(
                        content, encoding="ascii"
                    )

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self):
        script = Path(__file__).resolve().parents[1] / "trained_checkpoint.py"
        return subprocess.run(
            [
                sys.executable,
                "-P",
                "-B",
                str(script),
                "--checkpoint-dir",
                str(self.checkpoints),
                "--bank-dir",
                str(self.banks),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_reports_both_mode_roles_on_success(self):
        result = self.run_cli()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("mode=0 role=denoise", result.stdout)
        self.assertIn("mode=1 role=deblur", result.stdout)
        self.assertIn("all_words_matched=true", result.stdout)

    def test_loading_trained_state_dicts_does_not_consume_rng(self):
        before = torch.random.get_rng_state()

        load_trained_models(self.checkpoints, self.banks)

        self.assertTrue(torch.equal(torch.random.get_rng_state(), before))

    def test_missing_weight_bank_is_rejected(self):
        (self.banks / "mode0_denoise_w1.mem").unlink()

        with self.assertRaisesRegex(CheckpointValidationError, "mode0_denoise_w1.mem"):
            load_trained_models(self.checkpoints, self.banks)

    def test_cli_exits_nonzero_and_names_missing_bank(self):
        (self.banks / "mode0_denoise_w1.mem").unlink()

        result = self.run_cli()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mode0_denoise_w1.mem", result.stderr)

    def test_wrong_weight_word_is_rejected(self):
        bank = self.banks / "mode1_deblur_w2.hex"
        bank.write_text("01\n" + bank.read_text(encoding="ascii").split("\n", 1)[1], encoding="ascii")

        with self.assertRaisesRegex(CheckpointValidationError, "mode1_deblur_w2.hex"):
            load_trained_models(self.checkpoints, self.banks)

    def test_crlf_bank_records_load_and_match_the_known_bank(self):
        bank = self.banks / "mode0_denoise_w1.hex"
        original = bank.read_bytes()
        bank.write_bytes(b"\r\n".join(original.splitlines()) + b"\r\n")

        models = load_trained_models(self.checkpoints, self.banks)

        self.assertEqual(models[0].quantized_weights["w1"].size, BANK_COUNTS["w1"])
        self.assertIn(bank.name, models[0].bank_sha256)

    def test_lf_bank_records_load_and_match_the_known_bank(self):
        bank = self.banks / "mode0_denoise_w1.hex"
        original = bank.read_bytes()
        bank.write_bytes(b"\n".join(original.splitlines()) + b"\n")

        models = load_trained_models(self.checkpoints, self.banks)

        self.assertEqual(models[0].quantized_weights["w1"].size, BANK_COUNTS["w1"])
        self.assertIn(bank.name, models[0].bank_sha256)

    def test_malformed_record_separator_is_rejected_with_bank_path(self):
        bank = self.banks / "mode0_denoise_w1.hex"
        original = bank.read_bytes()
        separator = b"\r\n" if b"\r\n" in original else b"\n"
        bank.write_bytes(original.replace(separator, b"\x1c", 1))

        with self.assertRaisesRegex(
            CheckpointValidationError,
            r"mode0_denoise_w1\.hex.*record separator",
        ):
            load_trained_models(self.checkpoints, self.banks)

    def test_non_ascii_bank_byte_is_rejected_with_bank_path(self):
        bank = self.banks / "mode0_denoise_w1.hex"
        original = bank.read_bytes()
        bank.write_bytes(original.replace(b"\n", b"\xff\n", 1))

        with self.assertRaisesRegex(
            CheckpointValidationError,
            r"mode0_denoise_w1\.hex.*non-ASCII",
        ):
            load_trained_models(self.checkpoints, self.banks)

    def test_incompatible_checkpoint_shape_is_rejected(self):
        checkpoint = self.checkpoints / "mode0_denoise.pt"
        torch.save(
            {
                **{name: torch.zeros(shape, dtype=torch.float32) for name, shape in STATE_SHAPES.items()},
                "conv1.weight": torch.zeros((7, 1, 3, 3), dtype=torch.float32),
            },
            checkpoint,
        )

        with self.assertRaisesRegex(CheckpointValidationError, "conv1.weight"):
            load_trained_models(self.checkpoints, self.banks)


if __name__ == "__main__":
    unittest.main()
