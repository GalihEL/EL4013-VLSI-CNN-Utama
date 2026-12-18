import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integer_reference import conv2d_int8, integer_golden, round_shift_half_up


class SignedRoundingTests(unittest.TestCase):
    def test_halfway_values_and_neighbors_use_arithmetic_half_up(self):
        accumulators = np.array([-65, -64, -63, 63, 64, 65], dtype=np.int32)
        expected = np.array([-1, 0, 0, 0, 1, 1], dtype=np.int32)

        np.testing.assert_array_equal(round_shift_half_up(accumulators), expected)


class ConvolutionKnownAnswerTests(unittest.TestCase):
    def test_corner_padding_and_cross_channel_sum_happen_before_requantization(self):
        # Hand calculation at the sole pixel: (-32 * -2) + (-32 * -2) = 128,
        # then (128 + 64) >> 7 = 1. Every non-center tap is outside the image.
        pixels = np.array([[[-32]], [[-32]]], dtype=np.int8)
        weights = np.ones((1, 2, 3, 3), dtype=np.int8)
        weights[0, 0, 1, 1] = -2
        weights[0, 1, 1, 1] = -2
        bias = np.array([0], dtype=np.int32)

        actual = conv2d_int8(pixels, weights, bias, apply_relu=True)

        np.testing.assert_array_equal(actual, np.array([[[1]]], dtype=np.int8))

    def test_signed_output_clamps_both_extremes(self):
        pixels = np.zeros((1, 1, 1), dtype=np.int8)
        weights = np.zeros((1, 1, 3, 3), dtype=np.int8)

        positive = conv2d_int8(pixels, weights, np.array([32767], dtype=np.int32), apply_relu=False)
        negative = conv2d_int8(pixels, weights, np.array([-32768], dtype=np.int32), apply_relu=False)

        np.testing.assert_array_equal(positive, np.array([[[127]]], dtype=np.int8))
        np.testing.assert_array_equal(negative, np.array([[[-128]]], dtype=np.int8))

    def test_residual_is_added_before_the_final_signed_clamp(self):
        pixels = np.array([[[127]]], dtype=np.int8)
        weights = np.zeros((1, 1, 3, 3), dtype=np.int8)
        bias = np.array([-25600], dtype=np.int32)

        actual = conv2d_int8(pixels, weights, bias, apply_relu=False, residual=pixels)

        # (-25600 + 64) >> 7 = -200; -200 + 127 = -73.
        # Clamping the convolution before adding the residual would produce -1.
        np.testing.assert_array_equal(actual, np.array([[[-73]]], dtype=np.int8))


class ThreeLayerReferenceTests(unittest.TestCase):
    def test_zero_weights_preserve_only_the_centered_residual(self):
        image = np.array([[0, 128], [255, 1]], dtype=np.uint8)
        weights = {
            "w1": np.zeros((8, 1, 3, 3), dtype=np.int8),
            "b1": np.zeros((8,), dtype=np.int32),
            "w2": np.zeros((8, 8, 3, 3), dtype=np.int8),
            "b2": np.zeros((8,), dtype=np.int32),
            "w3": np.zeros((1, 8, 3, 3), dtype=np.int8),
            "b3": np.zeros((1,), dtype=np.int32),
        }

        maps = integer_golden(image, weights)

        expected_input = np.array([[[-128, 0], [127, -127]]], dtype=np.int8)
        np.testing.assert_array_equal(maps.input, expected_input)
        self.assertEqual(maps.conv1.shape, (8, 2, 2))
        self.assertEqual(maps.conv2.shape, (8, 2, 2))
        np.testing.assert_array_equal(maps.conv1, np.zeros((8, 2, 2), dtype=np.int8))
        np.testing.assert_array_equal(maps.conv2, np.zeros((8, 2, 2), dtype=np.int8))
        np.testing.assert_array_equal(maps.conv3, expected_input)
        np.testing.assert_array_equal(maps.output_0_255, image)


if __name__ == "__main__":
    unittest.main()
