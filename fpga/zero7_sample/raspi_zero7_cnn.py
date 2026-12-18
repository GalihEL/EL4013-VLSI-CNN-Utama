#!/usr/bin/env python3
"""Transfer one raw grayscale frame to ZERO7 over SPI0 in full-frame packets.

Wire protocol: one input SPI message is ``[0xA0 | mode, *pixels]``; one output
message is ``[0xC0, *zeroes(N)]``. Pi BCM GPIO22 is high while the first output
beat is available. Each complete packet must fit the kernel-reported spidev
``bufsiz`` so the py-spidev call uses a single ``SPI_IOC_MESSAGE`` and CS does
not need to remain asserted across internal chunks.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Callable


SPI_BUFSIZ_PATH = Path("/sys/module/spidev/parameters/bufsiz")
SPI_XFER2_MAX_BYTES = 4096


def read_bufsiz(path: Path = SPI_BUFSIZ_PATH) -> int:
    """Read the active kernel transfer limit; unknown limits fail closed."""
    try:
        value = int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"cannot read active spidev bufsiz from {path}: {exc}") from exc
    if value <= 0:
        raise RuntimeError(f"active spidev bufsiz must be positive, got {value}")
    return value


def _select_transfer(spi: object, transfer_size: int, bufsiz: int) -> tuple[Callable, str]:
    if transfer_size > bufsiz:
        raise ValueError(
            f"full {transfer_size}-byte SPI packet exceeds reported spidev bufsiz={bufsiz}; "
            "increase it at boot (for example spidev.bufsiz=32768) and reboot. "
            "The frame is not split because that would create separate SPI messages."
        )
    xfer3 = getattr(spi, "xfer3", None)
    if xfer3 is not None:
        return xfer3, "xfer3"
    xfer2 = getattr(spi, "xfer2", None)
    if transfer_size <= SPI_XFER2_MAX_BYTES and xfer2 is not None:
        return xfer2, "xfer2"
    raise RuntimeError(
        f"a {transfer_size}-byte single-message packet requires py-spidev xfer3; "
        f"xfer2 is limited to {SPI_XFER2_MAX_BYTES} bytes"
    )


def run_frame(
    *,
    spi: object,
    ready_input: Callable[[], bool],
    pixels: bytes,
    width: int,
    height: int,
    mode: int,
    speed_hz: int,
    timeout_s: float,
    bufsiz: int,
    output_path: Path,
    metrics_path: Path,
    monotonic: Callable[[], float] = time.monotonic,
    perf_counter_ns: Callable[[], int] = time.perf_counter_ns,
    sleep: Callable[[float], None] = time.sleep,
    physical_io_performed: bool = True,
) -> dict:
    """Exchange a complete frame using exactly two whole-frame SPI calls."""
    pixel_count = width * height
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    if len(pixels) != pixel_count:
        raise ValueError(f"input is {len(pixels)} bytes; expected exactly {pixel_count}")
    if mode not in (0, 1):
        raise ValueError("mode must be 0 or 1")
    if speed_hz <= 0 or speed_hz > 1_000_000:
        raise ValueError("synchronized SPI input is limited to 1 MHz")

    packet_size = pixel_count + 1
    transfer, transfer_api = _select_transfer(spi, packet_size, bufsiz)

    t_start = perf_counter_ns()
    write_response = transfer([0xA0 | mode, *pixels], speed_hz)
    t_write_done = perf_counter_ns()
    if len(write_response) != packet_size:
        raise RuntimeError(f"SPI write call returned {len(write_response)} bytes, expected {packet_size}")

    ready_deadline = monotonic() + timeout_s
    while not ready_input():
        if monotonic() >= ready_deadline:
            raise TimeoutError("ZERO7 result-ready GPIO22 did not assert before timeout")
        sleep(0.001)
    t_ready = perf_counter_ns()

    t_read_start = perf_counter_ns()
    read_response = transfer([0xC0, *([0] * pixel_count)], speed_hz)
    t_read_done = perf_counter_ns()
    if len(read_response) != packet_size:
        raise RuntimeError(f"SPI read call returned {len(read_response)} bytes, expected {packet_size}")
    output = bytes(read_response[1:])
    if len(output) != pixel_count:
        raise RuntimeError(f"received output length {len(output)}, expected {pixel_count}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)
    report = {
        "status": "host_transfer_completed",
        "physical_io_performed": physical_io_performed,
        "width": width,
        "height": height,
        "mode": mode,
        "input_bytes": len(pixels),
        "output_bytes": len(output),
        "spi_packet_bytes": packet_size,
        "spidev_bufsiz_bytes": bufsiz,
        "spi_api": transfer_api,
        "spi_speed_hz": speed_hz,
        "write_transfer_ms": (t_write_done - t_start) / 1e6,
        "result_wait_ms": (t_ready - t_write_done) / 1e6,
        "read_transfer_ms": (t_read_done - t_read_start) / 1e6,
        "host_total_ms": (t_read_done - t_start) / 1e6,
    }
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="exactly width*height raw grayscale bytes")
    parser.add_argument("output", type=Path, help="destination for restored raw grayscale bytes")
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--height", type=int, default=64)
    parser.add_argument("--mode", type=int, choices=(0, 1), required=True)
    parser.add_argument("--speed-hz", type=int, default=1_000_000)
    parser.add_argument("--timeout-s", type=float, default=30.0)
    parser.add_argument("--metrics", type=Path, default=Path("zero7_transfer_metrics.json"))
    args = parser.parse_args()
    try:
        bufsiz = read_bufsiz()
    except RuntimeError as exc:
        parser.error(str(exc))

    count = args.width * args.height
    if args.width <= 0 or args.height <= 0:
        parser.error("width and height must be positive")
    if args.speed_hz <= 0 or args.speed_hz > 1_000_000:
        parser.error("synchronized SPI input is limited to 1 MHz")
    pixels = args.input.read_bytes()
    if len(pixels) != count:
        parser.error(f"input is {len(pixels)} bytes; expected exactly {count}")

    try:
        import spidev
        from gpiozero import DigitalInputDevice
        from gpiozero.pins.lgpio import LGPIOFactory
    except ImportError as exc:
        parser.error(f"install py-spidev, gpiozero, and lgpio on Raspberry Pi: {exc}")

    packet_size = count + 1
    # Check before opening devices. xfer3 uses one block when packet_size is
    # no larger than bufsiz; xfer2 cannot carry the 4097-byte 64x64 packet.
    if packet_size > bufsiz:
        parser.error(
            f"full {packet_size}-byte SPI packet exceeds reported spidev bufsiz={bufsiz}; "
            "configure spidev.bufsiz=32768 at boot and reboot"
        )
    if packet_size > SPI_XFER2_MAX_BYTES and not hasattr(spidev.SpiDev, "xfer3"):
        parser.error("this frame requires py-spidev xfer3 for one SPI message; xfer2 is limited to 4096 bytes")

    spi = spidev.SpiDev()
    ready_pin = None
    try:
        spi.open(0, 0)
        spi.mode = 0
        spi.max_speed_hz = args.speed_hz
        spi.bits_per_word = 8
        ready_pin = DigitalInputDevice(22, pin_factory=LGPIOFactory(chip=0))
        report = run_frame(
            spi=spi,
            ready_input=lambda: bool(ready_pin.value),
            pixels=pixels,
            width=args.width,
            height=args.height,
            mode=args.mode,
            speed_hz=args.speed_hz,
            timeout_s=args.timeout_s,
            bufsiz=bufsiz,
            output_path=args.output,
            metrics_path=args.metrics,
        )
        print(json.dumps(report, indent=2))
    except (RuntimeError, TimeoutError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        if ready_pin is not None:
            ready_pin.close()
        spi.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
