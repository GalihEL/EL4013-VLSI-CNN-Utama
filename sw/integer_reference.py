"""Mathematical integer reference for the trained three-layer CNN."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np


def _typed_array(name: str, value: np.ndarray, dtype: np.dtype) -> np.ndarray:
    array = np.asarray(value)
    if array.dtype != dtype:
        raise TypeError(f"{name} must have dtype {dtype}, got {array.dtype}")
    return array


def round_shift_half_up(accumulator: int | np.ndarray, shift: int = 7) -> int | np.ndarray:
    """Apply the contract's literal ``(accumulator + 2**(shift-1)) >> shift``."""
    if type(shift) is not int or shift <= 0:
        raise ValueError("shift must be a positive integer")

    values = np.asarray(accumulator)
    if not np.issubdtype(values.dtype, np.integer):
        raise TypeError("accumulator must contain integers")
    if np.any(values < np.iinfo(np.int32).min) or np.any(values > np.iinfo(np.int32).max):
        raise OverflowError("accumulator must fit signed INT32")

    # Widen before adding the rounding offset so the mathematical operation
    # does not overflow at an INT32 endpoint.
    shifted = (values.astype(np.int64) + (1 << (shift - 1))) >> shift
    if values.ndim == 0:
        return int(shifted)
    return shifted


def conv2d_int8(
    ifmap: np.ndarray,
    weights: np.ndarray,
    bias: np.ndarray,
    *,
    apply_relu: bool,
    shift: int = 7,
    residual: np.ndarray | None = None,
) -> np.ndarray:
    """Compute one signed 3x3 same-padded convolution in CHW layout."""
    activations = _typed_array("ifmap", ifmap, np.dtype(np.int8))
    kernels = _typed_array("weights", weights, np.dtype(np.int8))
    biases = _typed_array("bias", bias, np.dtype(np.int32))
    if activations.ndim != 3 or min(activations.shape) < 1:
        raise ValueError("ifmap must have shape (channels, height, width) with nonzero dimensions")
    if kernels.ndim != 4 or min(kernels.shape) < 1 or kernels.shape[2:] != (3, 3):
        raise ValueError("weights must have shape (out_channels, in_channels, 3, 3)")
    if kernels.shape[1] != activations.shape[0]:
        raise ValueError("weight input channels do not match ifmap")
    if biases.shape != (kernels.shape[0],):
        raise ValueError("bias must have one INT32 value per output channel")
    if not isinstance(apply_relu, bool):
        raise TypeError("apply_relu must be bool")
    if residual is not None and apply_relu:
        raise ValueError("residual is only valid for the non-ReLU output layer")

    _, height, width = activations.shape
    outputs = kernels.shape[0]
    padded = np.pad(activations, ((0, 0), (1, 1), (1, 1)), mode="constant", constant_values=0)
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3), axis=(1, 2))
    products = np.einsum(
        "ihwkl,oikl->ohw",
        windows.astype(np.int64),
        kernels.astype(np.int64),
        optimize=True,
    )
    accumulators = products + biases.astype(np.int64)[:, None, None]
    if np.any(accumulators < np.iinfo(np.int32).min) or np.any(accumulators > np.iinfo(np.int32).max):
        raise OverflowError("INT32 accumulator overflow")

    requantized = round_shift_half_up(accumulators.astype(np.int32), shift)
    if residual is not None:
        skip = _typed_array("residual", residual, np.dtype(np.int8))
        if skip.shape != (outputs, height, width):
            raise ValueError("residual must match output shape")
        requantized = requantized + skip.astype(np.int64)

    lower, upper = (0, 127) if apply_relu else (-128, 127)
    return np.clip(requantized, lower, upper).astype(np.int8)


@dataclass(frozen=True)
class GoldenMaps:
    """Signed CHW activation maps for one grayscale input frame."""

    input: np.ndarray
    conv1: np.ndarray
    conv2: np.ndarray
    conv3: np.ndarray

    @property
    def output_0_255(self) -> np.ndarray:
        """Return the output residual map converted back to grayscale bytes."""
        return np.clip(self.conv3[0].astype(np.int16) + 128, 0, 255).astype(np.uint8)


def integer_golden(
    image_0_255: np.ndarray,
    quantized_weights: Mapping[str, np.ndarray],
    *,
    shift: int = 7,
) -> GoldenMaps:
    """Compute all three mathematical layers from one raw grayscale byte image."""
    image = np.asarray(image_0_255)
    if image.dtype != np.uint8 or image.ndim != 2 or min(image.shape) < 1:
        raise ValueError("image must be a nonempty two-dimensional uint8 grayscale array")
    required = {"w1", "b1", "w2", "b2", "w3", "b3"}
    missing = sorted(required - set(quantized_weights))
    if missing:
        raise ValueError(f"quantized weights are missing keys: {', '.join(missing)}")

    centered = (image.astype(np.int16) - 128).astype(np.int8)[None, :, :]
    first = conv2d_int8(
        centered,
        quantized_weights["w1"],
        quantized_weights["b1"],
        apply_relu=True,
        shift=shift,
    )
    second = conv2d_int8(
        first,
        quantized_weights["w2"],
        quantized_weights["b2"],
        apply_relu=True,
        shift=shift,
    )
    output = conv2d_int8(
        second,
        quantized_weights["w3"],
        quantized_weights["b3"],
        apply_relu=False,
        shift=shift,
        residual=centered,
    )
    return GoldenMaps(centered, first, second, output)
