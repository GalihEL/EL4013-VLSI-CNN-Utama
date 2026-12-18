"""Strict checkpoint, quantization-contract, and bank validation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


class CheckpointValidationError(ValueError):
    """Raised when a trained checkpoint or its exported banks are invalid."""


MODE_PREFIXES = {0: "mode0_denoise", 1: "mode1_deblur"}
STATE_SHAPES = {
    "conv1.weight": (8, 1, 3, 3),
    "conv1.bias": (8,),
    "conv2.weight": (8, 8, 3, 3),
    "conv2.bias": (8,),
    "conv3.weight": (1, 8, 3, 3),
    "conv3.bias": (1,),
}
BANK_STATE_KEYS = {
    "w1": ("conv1.weight", 8),
    "b1": ("conv1.bias", 32),
    "w2": ("conv2.weight", 8),
    "b2": ("conv2.bias", 32),
    "w3": ("conv3.weight", 8),
    "b3": ("conv3.bias", 32),
}


class RestorationCNN(nn.Module):
    """The notebook's FP32 model, with fake quantization disabled."""

    def __init__(self) -> None:
        super().__init__()
        self.conv1 = nn.Conv2d(1, 8, kernel_size=3, padding=1, bias=True)
        self.conv2 = nn.Conv2d(8, 8, kernel_size=3, padding=1, bias=True)
        self.conv3 = nn.Conv2d(8, 1, kernel_size=3, padding=1, bias=True)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        first = F.relu(self.conv1(x))
        second = F.relu(self.conv2(first))
        output = self.conv3(second) + x
        return output, first, second


@dataclass(frozen=True)
class LoadedTrainedMode:
    mode: int
    role: str
    checkpoint_path: Path
    checkpoint_sha256: str
    model: RestorationCNN
    quantized_weights: Mapping[str, np.ndarray]
    bank_sha256: Mapping[str, str]


def validate_quant_params(path: str | Path) -> dict:
    """Read and validate the fixed-point contract consumed by the RTL."""
    contract_path = Path(path)
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckpointValidationError(f"cannot read quantization contract {contract_path}: {exc}") from exc

    expected = {
        "img_size": 64,
        "channels": [1, 8, 8, 1],
        "kernel_size": 3,
        "padding": "same_zero_pad_1",
        "residual_skip_conv3": True,
        "input_offset": -128,
        "shift": 7,
        "rounding": "round_half_up_add_64_rshift_7",
    }
    if not isinstance(contract, dict):
        raise CheckpointValidationError(f"{contract_path}: contract root must be a JSON object")
    for key, value in expected.items():
        if contract.get(key) != value:
            raise CheckpointValidationError(
                f"{contract_path}: unsupported {key}: expected {value!r}, got {contract.get(key)!r}"
            )
    return contract


def quantize_state_dict(state: Mapping[str, torch.Tensor]) -> dict[str, np.ndarray]:
    """Re-quantize checkpoint tensors using the raw notebook's floor(x+0.5) rules."""
    quantized: dict[str, np.ndarray] = {}
    for bank, (key, _) in BANK_STATE_KEYS.items():
        if key not in state:
            raise CheckpointValidationError(f"checkpoint is missing {key}")
        value = state[key]
        if value.device.type != "cpu" or value.dtype != torch.float32:
            raise CheckpointValidationError(f"checkpoint tensor {key} must be CPU float32")
        raw = value.detach().numpy()
        if not np.all(np.isfinite(raw)):
            raise CheckpointValidationError(f"checkpoint tensor {key} contains non-finite values")
        if bank.startswith("w"):
            quantized[bank] = np.clip(np.floor(raw * 128.0 + 0.5), -128, 127).astype(np.int8)
        else:
            quantized[bank] = np.clip(
                np.floor(raw * (128.0 * 128.0) + 0.5),
                -1048576,
                1048575,
            ).astype(np.int32)
    return quantized


def _read_bank(path: Path, bits: int, expected_count: int) -> np.ndarray:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise CheckpointValidationError(f"required bank {path} cannot be read: {exc}") from exc
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError as exc:
        raise CheckpointValidationError(
            f"{path}: bank contains a non-ASCII byte at offset {exc.start}: {exc.reason}"
        ) from exc

    lines = text.split("\n")
    has_final_lf = text.endswith("\n")
    if has_final_lf:
        lines.pop()
    for index, line in enumerate(lines):
        if index < len(lines) - 1 or has_final_lf:
            if line.endswith("\r"):
                line = line[:-1]
                lines[index] = line
        if "\r" in line or any(ord(character) < 0x20 for character in line):
            raise CheckpointValidationError(
                f"{path}: malformed record separator in bank word {index}; expected LF or CRLF"
            )

    if len(lines) != expected_count:
        raise CheckpointValidationError(
            f"{path}: expected {expected_count} words, found {len(lines)}"
        )
    width = bits // 4
    pattern = re.compile(rf"[0-9a-fA-F]{{{width}}}")
    values = []
    sign_bit = 1 << (bits - 1)
    modulus = 1 << bits
    for index, line in enumerate(lines):
        if pattern.fullmatch(line) is None:
            raise CheckpointValidationError(
                f"{path}: word {index} must be exactly {width} hexadecimal digits"
            )
        word = int(line, 16)
        values.append(word - modulus if word & sign_bit else word)
    dtype = np.int8 if bits == 8 else np.int32
    return np.asarray(values, dtype=dtype)


def _validate_mode_banks(
    mode: int,
    bank_dir: Path,
    quantized: Mapping[str, np.ndarray],
) -> dict[str, str]:
    prefix = MODE_PREFIXES[mode]
    digests: dict[str, str] = {}
    for bank, (_, bits) in BANK_STATE_KEYS.items():
        expected = np.asarray(quantized[bank]).reshape(-1)
        for extension in (".hex", ".mem"):
            path = bank_dir / f"{prefix}_{bank}{extension}"
            actual = _read_bank(path, bits, expected.size)
            if not np.array_equal(actual, expected):
                mismatch = int(np.flatnonzero(actual != expected)[0])
                raise CheckpointValidationError(
                    f"{path}: bank word {mismatch} mismatch, "
                    f"checkpoint quantizes to {int(expected[mismatch])}, bank contains {int(actual[mismatch])}"
                )
            digests[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def load_trained_models(
    checkpoint_dir: str | Path,
    bank_dir: str | Path,
    quant_params_path: str | Path | None = None,
) -> dict[int, LoadedTrainedMode]:
    """Strictly load both CPU checkpoints and verify all matching bank words."""
    checkpoints = Path(checkpoint_dir)
    banks = Path(bank_dir)
    contract_file = Path(quant_params_path) if quant_params_path is not None else banks / "quant_params.json"
    validate_quant_params(contract_file)
    loaded: dict[int, LoadedTrainedMode] = {}

    for mode, prefix in MODE_PREFIXES.items():
        checkpoint_path = checkpoints / f"{prefix}.pt"
        if not checkpoint_path.is_file():
            raise CheckpointValidationError(f"required mode {mode} checkpoint is missing: {checkpoint_path}")
        try:
            state = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        except Exception as exc:
            raise CheckpointValidationError(
                f"cannot load mode {mode} checkpoint {checkpoint_path} as a weights-only CPU state dict: {exc}"
            ) from exc
        if not isinstance(state, Mapping):
            raise CheckpointValidationError(
                f"{checkpoint_path}: expected a state dict, got {type(state).__name__}"
            )
        keys = set(state)
        expected_keys = set(STATE_SHAPES)
        if keys != expected_keys:
            missing = sorted(expected_keys - keys)
            unexpected = sorted(keys - expected_keys)
            raise CheckpointValidationError(
                f"{checkpoint_path}: state-dict keys mismatch; missing={missing}, unexpected={unexpected}"
            )
        for name, shape in STATE_SHAPES.items():
            tensor = state[name]
            if not isinstance(tensor, torch.Tensor):
                raise CheckpointValidationError(f"{checkpoint_path}: {name} is not a tensor")
            if tuple(tensor.shape) != shape:
                raise CheckpointValidationError(
                    f"{checkpoint_path}: {name} shape mismatch, expected {shape}, got {tuple(tensor.shape)}"
                )
            if tensor.device.type != "cpu" or tensor.dtype != torch.float32:
                raise CheckpointValidationError(
                    f"{checkpoint_path}: {name} must load as CPU float32, got {tensor.device}/{tensor.dtype}"
                )

        # Create uninitialized CPU storage without the random default parameter
        # initialization. Strictly copying every checkpoint tensor below is the
        # only source of model weights in the trained path.
        with torch.device("meta"):
            model = RestorationCNN()
        model = model.to_empty(device="cpu")
        try:
            model.load_state_dict(state, strict=True)
        except RuntimeError as exc:
            raise CheckpointValidationError(f"{checkpoint_path}: strict model load failed: {exc}") from exc
        model.eval()
        quantized = quantize_state_dict(state)
        bank_digests = _validate_mode_banks(mode, banks, quantized)
        loaded[mode] = LoadedTrainedMode(
            mode=mode,
            role="denoise" if mode == 0 else "deblur",
            checkpoint_path=checkpoint_path,
            checkpoint_sha256=hashlib.sha256(checkpoint_path.read_bytes()).hexdigest(),
            model=model,
            quantized_weights=quantized,
            bank_sha256=bank_digests,
        )
    return loaded


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Strictly validate both trained checkpoints against their INT8/INT32 banks."
    )
    parser.add_argument(
        "--checkpoint-dir",
        default=os.environ.get("VLSI_CNN_CHECKPOINT_DIR"),
        help="directory containing mode0_denoise.pt and mode1_deblur.pt (or VLSI_CNN_CHECKPOINT_DIR)",
    )
    parser.add_argument(
        "--bank-dir",
        default=str(Path(__file__).resolve().parent / "trained_64x64"),
        help="directory containing quant_params.json and both .hex/.mem bank sets",
    )
    parser.add_argument("--quant-params", help="override the quant_params.json path")
    args = parser.parse_args(argv)
    if not args.checkpoint_dir:
        parser.error("--checkpoint-dir is required unless VLSI_CNN_CHECKPOINT_DIR is set")

    try:
        loaded = load_trained_models(args.checkpoint_dir, args.bank_dir, args.quant_params)
    except (CheckpointValidationError, OSError) as exc:
        print(f"ERROR: checkpoint/bank validation failed: {exc}", file=sys.stderr)
        return 1

    for mode, item in loaded.items():
        print(
            f"mode={mode} role={item.role} checkpoint={item.checkpoint_path.name} "
            f"sha256={item.checkpoint_sha256} bank_files={len(item.bank_sha256)} all_words_matched=true"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
