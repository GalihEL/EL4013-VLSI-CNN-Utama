"""CPU-only paired restoration evaluation and deterministic golden exporter."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from io import BytesIO
from pathlib import Path
from typing import Any, Mapping

SW_DIR = str(Path(__file__).resolve().parent)
if SW_DIR not in sys.path:
    sys.path.insert(0, SW_DIR)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from skimage import color, data, img_as_ubyte
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

from integer_reference import GoldenMaps, integer_golden
from trained_checkpoint import (
    CheckpointValidationError,
    LoadedTrainedMode,
    load_trained_models,
    validate_quant_params,
)
from verify_golden_exports import verify_manifest


MIN_PAIR_COUNT = 20
EXPECTED_MODE_KEYS = {"clean", "noisy", "blur"}
MODE_INPUT_KEY = {0: "noisy", 1: "blur"}
MODE_PREFIX = {0: "mode0_denoise", 1: "mode1_deblur"}
MODE_GAIN_LIMIT_DB = {0: 2.5, 1: 1.0}
STRESS_CROPS = (
    ("astronaut", "astronaut.png", 313, 299),
    ("camera", "camera.png", 67, 66),
    ("chelsea", "chelsea.png", 31, 231),
)
NATIVE_IMAGE_DIRECTORY = Path(data.__file__).resolve().parent
# Local package digests from scikit-image 0.26.0 data/_registry.py.
NATIVE_IMAGE_SHA256 = {
    "astronaut.png": "88431cd9653ccd539741b555fb0a46b61558b301d4110412b5bc28b5e3ea6cb5",
    "camera.png": "b0793d2adda0fa6ae899c03989482bff9a42d3d5690fc7e3648f2795d730c23a",
    "chelsea.png": "596aa1e7cb875eb79f437e310381d26b338a81c2da23439704a73c4651e8c4bb",
}


def encode_hex_text(values: np.ndarray, bits: int) -> bytes:
    """Serialize signed integers in flattened C order as canonical lowercase hex."""
    array = np.asarray(values)
    expected_dtype = np.dtype(np.int8 if bits == 8 else np.int32 if bits == 32 else np.int64)
    if bits not in (8, 32):
        raise ValueError("golden words must be 8 or 32 bits")
    if array.dtype != expected_dtype:
        raise TypeError(f"{bits}-bit golden values must have dtype {expected_dtype}, got {array.dtype}")
    if array.size == 0:
        raise ValueError("golden values cannot be empty")
    mask = (1 << bits) - 1
    width = bits // 4
    return "".join(f"{int(value) & mask:0{width}x}\n" for value in array.reshape(-1)).encode("ascii")


def decode_hex_text(payload: bytes, bits: int, expected_count: int) -> np.ndarray:
    """Decode a canonical two's-complement payload for independent array checks."""
    if bits not in (8, 32):
        raise ValueError("golden words must be 8 or 32 bits")
    width = bits // 4
    if not payload.endswith(b"\n") or b"\r" in payload:
        raise ValueError("golden payload must use LF-terminated lines")
    lines = payload.splitlines()
    if len(lines) != expected_count:
        raise ValueError(f"expected {expected_count} words, found {len(lines)}")
    values: list[int] = []
    sign = 1 << (bits - 1)
    modulus = 1 << bits
    for index, line in enumerate(lines):
        if len(line) != width or any(byte not in b"0123456789abcdef" for byte in line):
            raise ValueError(f"word {index} is not canonical {width}-digit lowercase hex")
        word = int(line, 16)
        values.append(word - modulus if word & sign else word)
    return np.asarray(values, dtype=np.int64)


def load_pair_fixture(path: str | Path) -> dict[str, np.ndarray]:
    """Load the original byte pairs without dtype conversion, resizing, or omission."""
    fixture = Path(path)
    try:
        with np.load(fixture, allow_pickle=False) as archive:
            keys = set(archive.files)
            if keys != EXPECTED_MODE_KEYS:
                missing = sorted(EXPECTED_MODE_KEYS - keys)
                unexpected = sorted(keys - EXPECTED_MODE_KEYS)
                raise ValueError(
                    f"paired fixture keys mismatch; missing={missing}, unexpected={unexpected}"
                )
            arrays = {key: np.array(archive[key], copy=True) for key in EXPECTED_MODE_KEYS}
    except (OSError, ValueError, EOFError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith("paired fixture keys mismatch"):
            raise
        raise ValueError(f"cannot read paired byte fixture {fixture}: {exc}") from exc

    reference_shape: tuple[int, ...] | None = None
    for name in ("clean", "noisy", "blur"):
        array = arrays[name]
        if array.dtype != np.uint8:
            raise ValueError(f"paired fixture {fixture}: {name} must be uint8, got {array.dtype}")
        if array.ndim != 3 or array.shape[1:] != (64, 64):
            raise ValueError(
                f"paired fixture {fixture}: {name} must have shape (N, 64, 64), got {array.shape}"
            )
        if reference_shape is None:
            reference_shape = array.shape
        elif array.shape != reference_shape:
            raise ValueError(
                f"paired fixture {fixture}: {name} shape {array.shape} differs from clean {reference_shape}"
            )
    assert reference_shape is not None
    if reference_shape[0] < MIN_PAIR_COUNT:
        raise ValueError(
            f"paired fixture {fixture}: expected at least {MIN_PAIR_COUNT} complete pairs, found {reference_shape[0]}"
        )
    if reference_shape[0] == 0:
        raise ValueError(f"paired fixture {fixture}: no image pairs")
    return arrays


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metrics(target: np.ndarray, prediction: np.ndarray) -> dict[str, float]:
    return {
        "psnr_db": float(peak_signal_noise_ratio(target, prediction, data_range=255)),
        "ssim": float(structural_similarity(target, prediction, data_range=255)),
    }


def _predict_fp32(item: LoadedTrainedMode, degraded_bytes: np.ndarray) -> np.ndarray:
    """Run the same final checkpoint with all fake quantization disabled."""
    centered = (degraded_bytes.astype(np.float32) - np.float32(128.0)) / np.float32(128.0)
    model_input = torch.from_numpy(centered[None, None, :, :])
    with torch.inference_mode():
        prediction, _, _ = item.model(model_input)
    output_0_255 = prediction[0, 0].cpu().numpy().astype(np.float64) * 128.0 + 128.0
    return np.clip(output_0_255, 0.0, 255.0)


def _activation_summary(per_image: list[dict[str, Any]], layer: str) -> dict[str, Any]:
    density_key = f"{layer}_nonzero_density"
    count_key = f"{layer}_nonzero_count"
    minimum = min(per_image, key=lambda item: item[density_key])
    return {
        "minimum_density": float(minimum[density_key]),
        "minimum_nonzero_count": int(minimum[count_key]),
        "minimum_case_id": minimum["case_id"],
        "required_strictly_greater_than": 0.10,
    }


def _aggregate_mode(
    mode: int,
    item: LoadedTrainedMode,
    pairs: Mapping[str, np.ndarray],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, GoldenMaps]]:
    input_key = MODE_INPUT_KEY[mode]
    per_image: list[dict[str, Any]] = []
    sample_maps: dict[str, GoldenMaps] = {}
    psnr: dict[str, list[float]] = {key: [] for key in ("degraded", "fp32", "int8")}
    ssim: dict[str, list[float]] = {key: [] for key in ("degraded", "fp32", "int8")}
    hidden_totals = {"conv1": 8 * 64 * 64, "conv2": 8 * 64 * 64}

    for index in range(len(pairs["clean"])):
        clean = pairs["clean"][index]
        degraded = pairs[input_key][index]
        maps = integer_golden(degraded, item.quantized_weights)
        fp32_prediction = _predict_fp32(item, degraded)
        int8_prediction = maps.output_0_255

        scored = {
            "degraded": _metrics(clean, degraded),
            "fp32": _metrics(clean, fp32_prediction),
            "int8": _metrics(clean, int8_prediction),
        }
        case_id = f"fixture_pair_{index:03d}"
        record: dict[str, Any] = {
            "case_id": case_id,
            "pair_index": index,
            "degraded_array": input_key,
            "clean_sha256": hashlib.sha256(clean.tobytes()).hexdigest(),
            "degraded_sha256": hashlib.sha256(degraded.tobytes()).hexdigest(),
            "psnr_db": {key: value["psnr_db"] for key, value in scored.items()},
            "ssim": {key: value["ssim"] for key, value in scored.items()},
        }
        for key in ("degraded", "fp32", "int8"):
            psnr[key].append(scored[key]["psnr_db"])
            ssim[key].append(scored[key]["ssim"])
        for layer, activation in (("conv1", maps.conv1), ("conv2", maps.conv2)):
            nonzero = int(np.count_nonzero(activation))
            record[f"{layer}_nonzero_count"] = nonzero
            record[f"{layer}_element_count"] = hidden_totals[layer]
            record[f"{layer}_nonzero_density"] = nonzero / hidden_totals[layer]
        per_image.append(record)
        if index == 0:
            sample_maps = {
                "clean": clean,
                "degraded": degraded,
                "fp32": fp32_prediction,
                "int8": int8_prediction,
                "golden": maps,
            }

    means = {
        variant: {
            "psnr_db": float(np.mean(psnr[variant])),
            "ssim": float(np.mean(ssim[variant])),
        }
        for variant in ("degraded", "fp32", "int8")
    }
    gain_db = means["int8"]["psnr_db"] - means["degraded"]["psnr_db"]
    fp32_int8_gap_db = abs(means["fp32"]["psnr_db"] - means["int8"]["psnr_db"])
    density_minima = {
        layer: _activation_summary(per_image, layer) for layer in ("conv1", "conv2")
    }
    thresholds = {
        "minimum_pairs": MIN_PAIR_COUNT,
        "int8_psnr_gain_minimum_db": MODE_GAIN_LIMIT_DB[mode],
        "fp32_int8_abs_psnr_gap_maximum_db": 0.5,
        "per_image_conv1_density_strictly_greater_than": 0.10,
        "per_image_conv2_density_strictly_greater_than": 0.10,
    }
    checks = {
        "pair_count": len(per_image) >= MIN_PAIR_COUNT,
        "int8_psnr_gain": gain_db >= MODE_GAIN_LIMIT_DB[mode],
        "fp32_int8_abs_psnr_gap": fp32_int8_gap_db <= 0.5,
        "all_conv1_densities": all(
            record["conv1_nonzero_density"] > 0.10 for record in per_image
        ),
        "all_conv2_densities": all(
            record["conv2_nonzero_density"] > 0.10 for record in per_image
        ),
    }
    summary: dict[str, Any] = {
        "mode": mode,
        "role": item.role,
        "pair_count": len(per_image),
        "input_array": input_key,
        "mean": means,
        "int8_psnr_gain_over_degraded_db": float(gain_db),
        "fp32_int8_abs_psnr_gap_db": float(fp32_int8_gap_db),
        "worst_cases": {
            variant: {
                "case_id": min(per_image, key=lambda record: record["psnr_db"][variant])["case_id"],
                "psnr_db": min(record["psnr_db"][variant] for record in per_image),
            }
            for variant in ("degraded", "fp32", "int8")
        },
        "hidden_activation_minima": density_minima,
        "thresholds": thresholds,
        "checks": checks,
        "passed": all(checks.values()),
        "per_image": per_image,
    }
    return summary, per_image, sample_maps


def _grayscale_native_image(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        if image.dtype == np.uint8:
            return image.astype(np.float32)
        if np.issubdtype(image.dtype, np.floating):
            return np.clip(image.astype(np.float32) * 255.0, 0.0, 255.0)
        raise ValueError(f"unsupported native grayscale dtype {image.dtype}")
    if image.ndim == 3 and image.shape[2] in (3, 4):
        return (color.rgb2gray(image[..., :3]).astype(np.float32) * np.float32(255.0))
    raise ValueError(f"unsupported native image shape {image.shape}")


def _make_blur_kernel() -> np.ndarray:
    size = 5
    angle_degrees = 25.0
    center = size // 2
    angle = math.radians(angle_degrees)
    motion = np.zeros((size, size), dtype=np.float32)
    for t in np.linspace(-center, center, size * 3):
        x = int(round(center + t * math.cos(angle)))
        y = int(round(center + t * math.sin(angle)))
        if 0 <= x < size and 0 <= y < size:
            motion[y, x] += 1.0
    yy, xx = np.mgrid[-center : center + 1, -center : center + 1]
    gaussian = np.exp(-((xx**2 + yy**2) / (2.0 * 1.1**2)))
    kernel = 0.65 * (motion / (motion.sum() + 1e-8)) + 0.35 * (gaussian / gaussian.sum())
    return (kernel / kernel.sum()).astype(np.float32)


def _load_native_stress_images(
    asset_directory: str | Path | None = None,
) -> dict[str, np.ndarray]:
    image_directory = (
        Path(asset_directory) if asset_directory is not None else NATIVE_IMAGE_DIRECTORY
    )
    images: dict[str, np.ndarray] = {}
    for name, source_file, _, _ in STRESS_CROPS:
        image_path = image_directory / source_file
        try:
            payload = image_path.read_bytes()
            actual_sha256 = hashlib.sha256(payload).hexdigest()
            if actual_sha256 != NATIVE_IMAGE_SHA256[source_file]:
                raise ValueError(
                    f"SHA-256 mismatch: expected {NATIVE_IMAGE_SHA256[source_file]}, "
                    f"got {actual_sha256}"
                )
            with Image.open(BytesIO(payload)) as image:
                if image.format != "PNG":
                    raise ValueError(f"expected PNG format, got {image.format}")
                image.load()
                images[name] = np.array(image)
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"cannot read installed native stress image {image_path}: {exc}"
            ) from exc
    return images


def _native_stress_pairs(
    asset_directory: str | Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, np.ndarray]]:
    images = _load_native_stress_images(asset_directory)
    clean_float: list[np.ndarray] = []
    metadata: list[dict[str, Any]] = []
    for name, source_file, y, x in STRESS_CROPS:
        source = images[name]
        gray = _grayscale_native_image(source)
        if y < 0 or x < 0 or y + 128 > gray.shape[0] or x + 128 > gray.shape[1]:
            raise ValueError(f"native crop {source_file} ({y}, {x}) is outside {gray.shape}")
        crop_float = np.ascontiguousarray(gray[y : y + 128, x : x + 128], dtype=np.float32)
        clean_bytes = img_as_ubyte(np.clip(crop_float / 255.0, 0.0, 1.0))
        clean_float.append(crop_float)
        metadata.append(
            {
                "case_id": f"{name}_y{y:03d}_x{x:03d}",
                "source_file": source_file,
                "source_file_sha256": NATIVE_IMAGE_SHA256[source_file],
                "source_native_shape": list(source.shape),
                "coordinate_yx": [y, x],
                "crop_shape": [128, 128],
                "source_image_pixel_sha256": hashlib.sha256(
                    np.ascontiguousarray(source).tobytes()
                ).hexdigest(),
                "clean_crop_sha256": hashlib.sha256(clean_bytes.tobytes()).hexdigest(),
                "clean_bytes": clean_bytes,
            }
        )
    clean_stack = np.stack(clean_float, axis=0).astype(np.float32, copy=False)
    noise = np.random.default_rng(202).normal(0.0, 25.0, size=clean_stack.shape).astype(np.float32)
    noisy_float = np.clip(clean_stack + noise, 0.0, 255.0)

    blur_kernel = torch.from_numpy(_make_blur_kernel()).view(1, 1, 5, 5)
    tensor = torch.from_numpy(clean_stack).unsqueeze(1)
    with torch.inference_mode():
        blurred_float = F.conv2d(F.pad(tensor, (2, 2, 2, 2), mode="reflect"), blur_kernel)
    blur_float = np.clip(blurred_float.squeeze(1).numpy(), 0.0, 255.0)
    pairs = {
        "clean": np.stack([item["clean_bytes"] for item in metadata]).astype(np.uint8),
        "noisy": np.rint(noisy_float).clip(0, 255).astype(np.uint8),
        "blur": np.rint(blur_float).clip(0, 255).astype(np.uint8),
    }
    for item in metadata:
        del item["clean_bytes"]
    return metadata, pairs


def _evaluate_native_stress(
    models: Mapping[int, LoadedTrainedMode],
) -> tuple[list[dict[str, Any]], dict[tuple[int, str], dict[str, Any]]]:
    crop_metadata, pairs = _native_stress_pairs()
    records: list[dict[str, Any]] = []
    golden_payloads: dict[tuple[int, str], dict[str, Any]] = {}
    for mode in (0, 1):
        item = models[mode]
        for index, crop in enumerate(crop_metadata):
            clean = pairs["clean"][index]
            degraded = pairs[MODE_INPUT_KEY[mode]][index]
            maps = integer_golden(degraded, item.quantized_weights)
            fp32 = _predict_fp32(item, degraded)
            int8 = maps.output_0_255
            scored = {
                "degraded": _metrics(clean, degraded),
                "fp32": _metrics(clean, fp32),
                "int8": _metrics(clean, int8),
            }
            case = {
                "mode": mode,
                "role": item.role,
                "case_id": crop["case_id"],
                "source_file": crop["source_file"],
                "source_file_sha256": crop["source_file_sha256"],
                "source_image_pixel_sha256": crop["source_image_pixel_sha256"],
                "source_native_shape": crop["source_native_shape"],
                "coordinate_yx": crop["coordinate_yx"],
                "crop_shape": crop["crop_shape"],
                "degradation": (
                    "Gaussian noise sigma=25, numpy.default_rng(seed=202), clip then np.rint to uint8"
                    if mode == 0
                    else "notebook 5x5 motion/Gaussian blur with reflect padding, clip then np.rint to uint8"
                ),
                "clean_sha256": crop["clean_crop_sha256"],
                "degraded_sha256": hashlib.sha256(degraded.tobytes()).hexdigest(),
                "psnr_db": {key: value["psnr_db"] for key, value in scored.items()},
                "ssim": {key: value["ssim"] for key, value in scored.items()},
            }
            records.append(case)
            golden_payloads[(mode, crop["case_id"])] = {
                "degraded": degraded,
                "maps": maps,
            }
    return records, golden_payloads


def _write_golden(
    output_root: Path,
    arrays: list[tuple[str, np.ndarray, int, str, str]],
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for relative_base, array, bits, layout, encoding in arrays:
        payload = encode_hex_text(array, bits)
        decoded = decode_hex_text(payload, bits, int(array.size))
        if not np.array_equal(decoded.reshape(array.shape), array.astype(np.int64)):
            raise ValueError(f"internal exported word decode mismatch for {relative_base}")
        for extension in (".hex", ".mem"):
            relative_path = f"{relative_base}{extension}"
            target = output_root / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            entries.append(
                {
                    "path": relative_path.replace("\\", "/"),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "word_width_bits": bits,
                    "word_count": int(array.size),
                    "shape": list(array.shape),
                    "layout": layout,
                    "encoding": encoding,
                }
            )
    return entries


def _make_golden_exports(
    output_root: Path,
    models: Mapping[int, LoadedTrainedMode],
    mode_samples: Mapping[int, Mapping[str, Any]],
    stress_payloads: Mapping[tuple[int, str], Mapping[str, Any]],
    contract_sha256: str,
) -> dict[str, Any]:
    arrays: list[tuple[str, np.ndarray, int, str, str]] = []
    by_mode: dict[str, Any] = {}
    for mode in (0, 1):
        item = models[mode]
        prefix = MODE_PREFIX[mode]
        for bank, bits in (("w1", 8), ("b1", 32), ("w2", 8), ("b2", 32), ("w3", 8), ("b3", 32)):
            layout = "OIHW C-order flatten" if bank.startswith("w") else "O-channel order"
            arrays.append(
                (
                    f"golden/banks/{prefix}_{bank}",
                    item.quantized_weights[bank],
                    bits,
                    layout,
                    "signed two's-complement lowercase hexadecimal, LF per word",
                )
            )

        maps = mode_samples[mode]["golden"]
        base = f"golden/64/{prefix}_pair_000"
        for name, array, layout in (
            ("input", maps.input, "CHW centered grayscale, pixel byte minus 128"),
            ("conv1", maps.conv1, "CHW post-requantization ReLU"),
            ("conv2", maps.conv2, "CHW post-requantization ReLU"),
            ("conv3", maps.conv3, "CHW signed residual output"),
        ):
            arrays.append(
                (
                    f"{base}/{name}",
                    array,
                    8,
                    layout,
                    "signed INT8 two's-complement lowercase hexadecimal, LF per word",
                )
            )
        by_mode[prefix] = {
            "mode": mode,
            "role": item.role,
            "weights": {
                "w1": {"shape": [8, 1, 3, 3], "word_count": 72, "layout": "OIHW"},
                "b1": {"shape": [8], "word_count": 8, "layout": "O"},
                "w2": {"shape": [8, 8, 3, 3], "word_count": 576, "layout": "OIHW"},
                "b2": {"shape": [8], "word_count": 8, "layout": "O"},
                "w3": {"shape": [1, 8, 3, 3], "word_count": 72, "layout": "OIHW"},
                "b3": {"shape": [1], "word_count": 1, "layout": "O"},
            },
            "golden_64_case": {
                "case_id": "fixture_pair_000",
                "maps": {
                    "input": {"shape": [1, 64, 64], "word_count": 4096},
                    "conv1": {"shape": [8, 64, 64], "word_count": 32768},
                    "conv2": {"shape": [8, 64, 64], "word_count": 32768},
                    "conv3": {"shape": [1, 64, 64], "word_count": 4096},
                },
            },
            "golden_128_cases": [],
        }

        for _, source_file, y, x in STRESS_CROPS:
            crop_id = f"{source_file.removesuffix('.png')}_y{y:03d}_x{x:03d}"
            payload = stress_payloads[(mode, crop_id)]
            stress_maps: GoldenMaps = payload["maps"]
            stress_base = f"golden/128/{prefix}_{crop_id}"
            for name, array, layout in (
                ("input", stress_maps.input, "CHW centered grayscale, pixel byte minus 128"),
                ("conv1", stress_maps.conv1, "CHW post-requantization ReLU"),
                ("conv2", stress_maps.conv2, "CHW post-requantization ReLU"),
                ("conv3", stress_maps.conv3, "CHW signed residual output"),
            ):
                arrays.append(
                    (
                        f"{stress_base}/{name}",
                        array,
                        8,
                        layout,
                        "signed INT8 two's-complement lowercase hexadecimal, LF per word",
                    )
                )
            by_mode[prefix]["golden_128_cases"].append(
                {
                    "case_id": crop_id,
                    "maps": {
                        "input": {"shape": [1, 128, 128], "word_count": 16384},
                        "conv1": {"shape": [8, 128, 128], "word_count": 131072},
                        "conv2": {"shape": [8, 128, 128], "word_count": 131072},
                        "conv3": {"shape": [1, 128, 128], "word_count": 16384},
                    },
                }
            )

    entries = _write_golden(output_root, arrays)
    manifest = {
        "schema_version": 1,
        "producer": "sw/evaluate_export.py",
        "quant_params_sha256": contract_sha256,
        "canonical_format": {
            "line_ending": "LF",
            "word_case": "lowercase",
            "word_format": "fixed-width two's-complement hexadecimal; one word per line",
            "mem_and_hex": "byte-identical payloads",
            "flatten_order": "NumPy C order; convolution weights OIHW; maps CHW",
            "input_encoding": "centered byte, signed INT8 value = grayscale uint8 - 128",
        },
        "modes": by_mode,
        "files": sorted(entries, key=lambda entry: entry["path"]),
    }
    manifest_path = output_root / "golden_checksums.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    errors = verify_manifest(output_root)
    if errors:
        raise ValueError("exported golden verification failed: " + "; ".join(errors))
    return manifest


def _save_samples(
    output_path: Path,
    mode_samples: Mapping[int, Mapping[str, Any]],
    mode_summaries: Mapping[int, Mapping[str, Any]],
) -> None:
    figure, axes = plt.subplots(2, 4, figsize=(12, 6.5), dpi=140)
    titles = (
        ("Clean target", "clean"),
        ("Degraded byte input", "degraded"),
        ("Same-checkpoint FP32", "fp32"),
        ("Integer golden", "int8"),
    )
    for row, mode in enumerate((0, 1)):
        sample = mode_samples[mode]
        for column, (label, name) in enumerate(titles):
            image = sample[name]
            if image.dtype != np.uint8:
                image = np.rint(np.clip(image, 0.0, 255.0)).astype(np.uint8)
            axes[row, column].imshow(image, cmap="gray", vmin=0, vmax=255)
            axes[row, column].set_title(label, fontsize=9)
            axes[row, column].axis("off")
        summary = mode_summaries[mode]
        axes[row, 0].set_ylabel(
            f"Mode {mode}: {summary['role']}\nmean INT8 gain {summary['int8_psnr_gain_over_degraded_db']:+.2f} dB",
            fontsize=9,
        )
    figure.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, format="png", metadata={"Software": "paired-evaluator"})
    plt.close(figure)


def evaluate(
    pair_fixture: str | Path,
    checkpoint_dir: str | Path,
    bank_dir: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    fixture_path = Path(pair_fixture)
    checkpoint_path = Path(checkpoint_dir)
    bank_path = Path(bank_dir)
    output_root = Path(output_dir)
    arrays = load_pair_fixture(fixture_path)
    contract_path = bank_path / "quant_params.json"
    contract = validate_quant_params(contract_path)
    models = load_trained_models(checkpoint_path, bank_path, contract_path)
    torch.set_num_threads(1)

    mode_summaries: dict[int, Any] = {}
    mode_samples: dict[int, Any] = {}
    for mode in (0, 1):
        summary, _, sample = _aggregate_mode(mode, models[mode], arrays)
        mode_summaries[mode] = summary
        mode_samples[mode] = sample
        if not summary["passed"]:
            failed = [key for key, value in summary["checks"].items() if not value]
            raise ValueError(
                f"mode {mode} ({models[mode].role}) failed model gate checks: {', '.join(failed)}"
            )

    stress_records, stress_payloads = _evaluate_native_stress(models)
    fixture_digest = _sha256_file(fixture_path)
    contract_digest = _sha256_file(contract_path)
    metrics_document: dict[str, Any] = {
        "schema_version": 1,
        "evaluation": {
            "device": "cpu",
            "torch_threads": 1,
            "fake_quantization": "disabled; FP32 uses the same final QAT checkpoint weights",
            "input_contract": "same source uint8 degraded bytes for FP32 and integer inference; no contrast rescaling",
            "metric_contract": "paired clean uint8 target, PSNR and SSIM with data_range=255; per-mode unweighted image mean",
            "quant_params": contract,
            "quant_params_sha256": contract_digest,
            "checkpoint_identity": {
                MODE_PREFIX[mode]: {
                    "role": models[mode].role,
                    "filename": models[mode].checkpoint_path.name,
                    "sha256": models[mode].checkpoint_sha256,
                    "quantized_bank_files_matched": len(models[mode].bank_sha256),
                    "verified_bank_sha256": dict(sorted(models[mode].bank_sha256.items())),
                }
                for mode in (0, 1)
            },
            "paired_fixture": {
                "filename": fixture_path.name,
                "sha256": fixture_digest,
                "arrays": {
                    name: {"shape": list(array.shape), "dtype": str(array.dtype)}
                    for name, array in arrays.items()
                },
                "pair_count_per_mode": int(arrays["clean"].shape[0]),
                "provenance": {
                    "dataset": "Flowers102 grayscale 64x64 patches",
                    "notebook": "sw/train_colab_dual_mode.ipynb",
                    "source_split": "Flowers102 split='val' as declared by the notebook; per-sample IDs are absent from the supplied fixture",
                    "crop_seed": 999,
                    "crop_method": "notebook extract_gray_crops sampled random valid top-left crop coordinates with numpy.default_rng(seed=999); inputs smaller than the crop were conditionally resized to at least 64x64 before cropping",
                    "per_sample_source_ids_available": False,
                    "resize_branch_per_sample_known": False,
                    "evaluator_input_use": "consume each provided 64x64 uint8 degraded/clean pair unchanged; no crop, resize, or source-ID mapping is applied",
                    "independence_claim": "No independent source-ID or split reconstruction is claimed.",
                    "mode0_degradation": "Gaussian noise sigma=25, NumPy default_rng seed 202; pairs are supplied byte arrays",
                    "mode1_degradation": "notebook 5x5 25-degree motion/Gaussian blend with reflect padding; pairs are supplied byte arrays",
                },
            },
        },
        "64x64": {
            "dataset": "Flowers102_grayscale_64x64",
            "evaluated_pair_count_per_mode": int(arrays["clean"].shape[0]),
            "mode_summaries": {
                MODE_PREFIX[mode]: mode_summaries[mode] for mode in (0, 1)
            },
        },
        "128x128_native_stress": {
            "separate_from_64x64_benchmark": True,
            "image_source": "directly read installed scikit-image 0.26.0 PNG files; each file is checked against its package SHA-256 with no data accessor or download",
            "license_provenance": {
                "astronaut.png": "NASA public domain, as documented for scikit-image sample data",
                "camera.png": "CC0, as documented for scikit-image sample data",
                "chelsea.png": "CC0, as documented for scikit-image sample data",
            },
            "coordinate_convention": "top-left (y, x) in native grayscale image; 128x128 crop; coordinates selected with seed 999 and fixed by the accepted contract",
            "grayscale_conversion": "camera is retained as uint8 grayscale; RGB sources use skimage.color.rgb2gray then scale to [0,255]; clean metric bytes use img_as_ubyte rounding",
            "degradation_byte_rounding": "clip each notebook degradation to [0,255], then np.rint to uint8 before inference and scoring",
            "mode0_noise": "Gaussian sigma=25 generated over the ordered three-crop stack by numpy.default_rng(seed=202)",
            "mode1_blur": "same notebook 5x5 motion/Gaussian kernel and torch reflect padding applied to native grayscale float crops",
            "cases": stress_records,
        },
        "known_limitations": [
            "Flowers102 pair fixture has no per-sample source identifiers, so source IDs and split independence cannot be independently reconstructed.",
            "The native 128x128 cases are deterministic stress checks only and do not contribute to 64x64 Flowers102 metrics or thresholds.",
            "Results are CPU reference measurements, not FPGA fit, timing, board latency, or physical throughput evidence.",
        ],
    }

    output_root.mkdir(parents=True, exist_ok=True)
    manifest = _make_golden_exports(
        output_root,
        models,
        mode_samples,
        stress_payloads,
        contract_digest,
    )
    metrics_document["golden_exports"] = {
        "manifest": "golden_checksums.json",
        "file_count": len(manifest["files"]),
        "64x64_representative_pair_per_mode": "pair index 0",
        "128x128_stress_case_count": len(stress_records),
        "layouts": "weights OIHW, biases O, activations CHW, input centered signed byte",
        "sha256_validation": "manifest independently re-read and checked by sw/verify_golden_exports.py",
    }
    (output_root / "model_metrics.json").write_text(
        json.dumps(metrics_document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    _save_samples(
        output_root / "restoration_samples.png",
        mode_samples,
        mode_summaries,
    )
    return metrics_document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate both real QAT checkpoints on the supplied uint8 Flowers102 pairs, "
            "run native 128x128 stress cases, and export deterministic signed golden vectors."
        )
    )
    parser.add_argument("--pair-fixture", required=True, help="NPZ with clean/noisy/blur uint8 arrays")
    parser.add_argument(
        "--checkpoint-dir",
        default=os.environ.get("VLSI_CNN_CHECKPOINT_DIR"),
        help="directory containing both final mode checkpoints (or VLSI_CNN_CHECKPOINT_DIR)",
    )
    parser.add_argument(
        "--bank-dir",
        default=str(Path(__file__).resolve().parent / "trained_64x64"),
        help="tracked banks and quant_params.json directory",
    )
    parser.add_argument("--output-dir", required=True, help="owned output directory for metrics and goldens")
    parser.add_argument("--torch-threads", type=int, default=1, help="CPU torch thread count (default: 1)")
    args = parser.parse_args(argv)
    if not args.checkpoint_dir:
        parser.error("--checkpoint-dir is required unless VLSI_CNN_CHECKPOINT_DIR is set")
    if args.torch_threads != 1:
        parser.error("the reproducible CPU evaluator requires --torch-threads 1")

    try:
        report = evaluate(
            args.pair_fixture,
            args.checkpoint_dir,
            args.bank_dir,
            args.output_dir,
        )
    except (CheckpointValidationError, OSError, RuntimeError, ValueError, TypeError) as exc:
        print(f"ERROR: model evaluation/export failed: {exc}", file=sys.stderr)
        return 1
    for mode in (0, 1):
        summary = report["64x64"]["mode_summaries"][MODE_PREFIX[mode]]
        print(
            f"mode={mode} role={summary['role']} pairs={summary['pair_count']} "
            f"mean_psnr={summary['mean']['degraded']['psnr_db']:.4f}/"
            f"{summary['mean']['fp32']['psnr_db']:.4f}/"
            f"{summary['mean']['int8']['psnr_db']:.4f} dB "
            f"gain={summary['int8_psnr_gain_over_degraded_db']:+.4f} dB "
            f"fp32_int8_gap={summary['fp32_int8_abs_psnr_gap_db']:.4f} dB "
            f"hidden_min={summary['hidden_activation_minima']['conv1']['minimum_density']:.4%}/"
            f"{summary['hidden_activation_minima']['conv2']['minimum_density']:.4%} "
            f"passed={summary['passed']}"
        )
    print(
        "native_128_stress_cases="
        f"{len(report['128x128_native_stress']['cases'])} "
        f"golden_files={report['golden_exports']['file_count']} "
        f"output={Path(args.output_dir)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
