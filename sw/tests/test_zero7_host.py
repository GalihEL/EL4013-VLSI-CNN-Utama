import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_PATH = REPO_ROOT / "fpga" / "zero7_sample" / "raspi_zero7_cnn.py"
sys.path.insert(0, str(HOST_PATH.parent))
import raspi_zero7_cnn as host


class FakeSpi:
    def __init__(self):
        self.calls = []

    def xfer3(self, payload, speed_hz, /):
        self.calls.append(("xfer3", list(payload), speed_hz))
        if payload[0] == 0xC0:
            return [0xC0, *(i & 0xFF for i in range(len(payload) - 1))]
        return [0] * len(payload)


class FakeXfer2Spi:
    def __init__(self):
        self.calls = []

    def xfer2(self, payload, speed_hz, /):
        self.calls.append(("xfer2", list(payload), speed_hz))
        if payload[0] == 0xC0:
            return [0xC0, *(i & 0xFF for i in range(len(payload) - 1))]
        return [0] * len(payload)


class Zero7HostTransferTests(unittest.TestCase):
    def run_mocked(self, width, height, bufsiz, spi):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        pixels = bytes(i & 0xFF for i in range(width * height))
        ticks = iter((1_000_000_000, 1_100_000_000, 1_600_000_000, 1_600_000_000, 1_800_000_000))
        report = host.run_frame(
            spi=spi,
            ready_input=lambda: True,
            pixels=pixels,
            width=width,
            height=height,
            mode=1,
            speed_hz=1_000_000,
            timeout_s=10,
            bufsiz=bufsiz,
            output_path=root / "out" / "restored.raw",
            metrics_path=root / "metrics.json",
            monotonic=lambda: 42.0,
            perf_counter_ns=lambda: next(ticks),
            sleep=lambda _: self.fail("ready was already high"),
            physical_io_performed=False,
        )
        self.addCleanup(temp.cleanup)
        return root, pixels, report

    def test_64x64_packet_uses_two_unsplit_xfer3_messages_and_records_metrics(self):
        spi = FakeSpi()
        root, pixels, report = self.run_mocked(64, 64, 32768, spi)
        packet_size = 4097
        self.assertEqual(len(spi.calls), 2)
        self.assertEqual([call[0] for call in spi.calls], ["xfer3", "xfer3"])
        self.assertEqual([len(call[1]) for call in spi.calls], [packet_size, packet_size])
        self.assertEqual([call[2] for call in spi.calls], [1_000_000, 1_000_000])
        self.assertEqual(spi.calls[0][1][0], 0xA1)
        self.assertEqual(spi.calls[0][1][1:], list(pixels))
        self.assertEqual(spi.calls[1][1][0], 0xC0)
        self.assertEqual(spi.calls[1][1][1:], [0] * len(pixels))
        self.assertEqual((root / "out" / "restored.raw").read_bytes(), bytes(i & 0xFF for i in range(4096)))
        self.assertEqual(report["spi_packet_bytes"], 4097)
        self.assertEqual(report["spidev_bufsiz_bytes"], 32768)
        self.assertEqual(report["physical_io_performed"], False)
        self.assertEqual(report["write_transfer_ms"], 100.0)
        self.assertEqual(report["result_wait_ms"], 500.0)
        self.assertEqual(report["read_transfer_ms"], 200.0)
        self.assertEqual(report["host_total_ms"], 800.0)
        self.assertEqual(json.loads((root / "metrics.json").read_text()), report)

    def test_128x128_packet_uses_two_unsplit_xfer3_messages(self):
        spi = FakeSpi()
        _, _, report = self.run_mocked(128, 128, 32768, spi)
        self.assertEqual([len(call[1]) for call in spi.calls], [16385, 16385])
        self.assertEqual(report["input_bytes"], 16384)
        self.assertEqual(report["output_bytes"], 16384)

    def test_4096_buffer_rejects_64x64_before_any_spi_call(self):
        spi = FakeSpi()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "4097-byte SPI packet exceeds reported spidev bufsiz=4096"):
                host.run_frame(
                    spi=spi,
                    ready_input=lambda: True,
                    pixels=bytes(4096),
                    width=64,
                    height=64,
                    mode=0,
                    speed_hz=1_000_000,
                    timeout_s=1,
                    bufsiz=4096,
                    output_path=root / "out.raw",
                    metrics_path=root / "metrics.json",
                )
        self.assertEqual(spi.calls, [])

    def test_small_packet_uses_positional_xfer2_speed_when_xfer3_is_missing(self):
        spi = FakeXfer2Spi()
        _, _, report = self.run_mocked(4, 4, 4096, spi)
        self.assertEqual([call[0] for call in spi.calls], ["xfer2", "xfer2"])
        self.assertEqual([len(call[1]) for call in spi.calls], [17, 17])
        self.assertEqual([call[2] for call in spi.calls], [1_000_000, 1_000_000])
        self.assertEqual(report["spi_api"], "xfer2")


if __name__ == "__main__":
    unittest.main()
