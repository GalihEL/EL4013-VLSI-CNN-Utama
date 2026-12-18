"""Count logical storage declared by the ZERO7 frame core, before synthesis."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BANKS = ROOT / "sw" / "trained_64x64"
BRAM_CAPACITY_BYTES = 45 * 36 * 1024 // 8


def signed_words(path: Path, expected: int, word_bytes: int) -> list[int]:
    words = path.read_text().split()
    if len(words) != expected or any(
        len(word) != 2 * word_bytes or any(digit not in "0123456789abcdefABCDEF" for digit in word)
        for word in words
    ):
        raise ValueError(f"Wrong word count or width in {path}")
    return [int.from_bytes(bytes.fromhex(word), byteorder="big", signed=True) for word in words]


def audit_parameters() -> tuple[dict[str, int], dict[str, list[int]]]:
    contract = json.loads((BANKS / "quant_params.json").read_text())
    channels = contract["channels"]
    kernel = contract["kernel_size"]
    if channels != [1, 8, 8, 1] or kernel != 3:
        raise ValueError("The storage calculation models the current 1-8-8-1, 3x3 RTL")
    counts, accumulator_bounds = {}, {}
    for mode in ("mode0_denoise", "mode1_deblur"):
        size = 0
        layer_bounds = []
        for layer, (cin, cout) in enumerate(zip(channels, channels[1:]), 1):
            fan_in = kernel**2 * cin
            weights = signed_words(BANKS / f"{mode}_w{layer}.mem", fan_in * cout, 1)
            biases = signed_words(BANKS / f"{mode}_b{layer}.mem", cout, 4)
            size += len(weights) + 4 * len(biases)
            # Covers all sums along an INT8 dot product, including the INT32 bias.
            layer_bounds.append(max(
                abs(bias) + 128 * sum(abs(w) for w in weights[channel * fan_in:(channel + 1) * fan_in])
                for channel, bias in enumerate(biases)
            ))
        counts[mode] = size
        accumulator_bounds[mode] = layer_bounds
    return counts, accumulator_bounds


def frame_storage(size: int, params: int) -> dict:
    full_depth = size * ((size + 2) // 3)
    input_output = 2 * 3 * full_depth
    # One independent read and write per bank. Example mappings: RAMB18E1
    # 2048x9 for 8 data bits, RAMB36E1 SDP 512x72 for 64 data bits.
    # Round each bank separately before multiplying by the number of banks.
    frame_ramb18 = 6 * ((full_depth + 2047) // 2048)
    baseline_hidden_ramb36 = 6 * ((full_depth + 511) // 512)
    proposed_hidden_ramb36 = 6 * ((size + 511) // 512)
    return {
        "size": size,
        "input_output_banks": {"count": 6, "word_bits": 8, "depth_each": full_depth},
        "baseline_hidden_banks": {"count": 6, "word_bits": 64, "depth_each": full_depth},
        "proposed_hidden_banks": {"count": 6, "word_bits": 64, "depth_each": size},
        "stored_input_and_output_bytes": input_output,
        "baseline_hidden_bytes": 2 * 3 * full_depth * 8,
        "proposed_hidden_bytes": 2 * 3 * size * 8,
        "baseline_total_bytes": input_output + 2 * 3 * full_depth * 8 + params,
        "proposed_total_bytes": input_output + 2 * 3 * size * 8 + params,
        "example_frame_store_bram_mapping": {
            "frame_ramb18": frame_ramb18,
            "baseline_hidden_ramb36": baseline_hidden_ramb36,
            "proposed_hidden_ramb36": proposed_hidden_ramb36,
            "baseline_ramb36_equivalent": frame_ramb18 / 2 + baseline_hidden_ramb36,
            "proposed_ramb36_equivalent": frame_ramb18 / 2 + proposed_hidden_ramb36,
        },
    }


def main() -> None:
    banks, accumulator_bounds = audit_parameters()
    evidence = {
        "scope": "Declared frame stores and trained ROM payload only; excludes registers and mapping overhead",
        "target": "xc7s25csga225-1",
        "bram_capacity_bytes": BRAM_CAPACITY_BYTES,
        "bram_mapping_scope": "Hypothetical fixed-width packing of frame stores; excludes ROM and is not a Vivado result",
        "bram_mapping_reference": "https://docs.amd.com/r/2025.2-English/ug953-vivado-7series-libraries/BRAM_SDP_MACRO",
        "parameter_bytes_per_mode": banks,
        "max_absolute_accumulator_bound_by_mode_and_layer": accumulator_bounds,
        "all_bounds_fit_signed_int32": all(
            bound <= 2**31 - 1 for bounds in accumulator_bounds.values() for bound in bounds
        ),
        "dimensions": [frame_storage(size, sum(banks.values())) for size in (64, 128)],
    }
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
