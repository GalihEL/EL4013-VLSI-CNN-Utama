# ZERO7 CNN frame transport

`zero7_cnn_top` keeps the board's 20 MHz `CLK20M` input on B13 and uses a
`PLLE2_BASE` (VCO 1000 MHz, output divide 20) plus BUFG for a 50 MHz `core_clk`.
The core reset is held until PLL lock and then released through two core-clock
stages. `SIM_BYPASS_PLL=1` bypasses the vendor clock primitive in simulation;
the hardware top default is `0`.

The Pi side uses one SPI transaction per full frame, not one software call per
pixel. Open `/dev/spidev0.0` in mode 0 at no more than 1 MHz. Write
`0xA0 | mode` followed by exactly `IMG_W*IMG_H` grayscale bytes with CS held
low. Wait for Pi BCM GPIO22 (`rp_gpio22`) to assert, then clock one output
transaction by sending `0xC0` followed by the same number of zero bytes. The
restored bytes are returned during the dummy-byte portion. `raspi_zero7_cnn.py`
implements this flow and writes separate write, wait, read, and total wall-time
fields for an actual board run.

The SPI pins are J6 `RP_GPIO11` (SCLK), `RP_GPIO10` (MOSI), `RP_GPIO9` (MISO),
and `RP_GPIO8` (CS_n). The official connection table also lists JP11(CUT) for
GPIO11 and JP9(CUT) for GPIO10 in its second connection column; confirm the
board's physical jumper/continuity state before wiring. The top uses GPIO22
for result-ready and R3/R2 for busy/error status. N1 is deliberately unused
because the connection table identifies it as WS2812B data. R4 is named
`GPIO_PSW` / SW1; the manual text does not state its polarity, so the RTL
currently treats `btn` as an active-low reset assumption that needs board
confirmation.

The result-ready GPIO indicates that the core is holding the first output beat.
The wrapper then holds each output beat under SPI byte pacing until its full
byte has been shifted out. A truncated/oversized command or an unexpected core
frame error lights the error LED; reset with SW1 before restarting a malformed
partial frame. No real Pi/ZERO7 transfer, electrical continuity, measured
latency, or physical PLL lock has been verified yet.

The host checks `/sys/module/spidev/parameters/bufsiz` before opening SPI and
requires each command-plus-frame packet to fit in that limit. This matters
because py-spidev `xfer3` divides oversized inputs into multiple
`SPI_IOC_MESSAGE(1)` calls; CS continuity between those calls is not used by
this protocol. The host sends the full frame as one xfer call, passing speed
as a positional argument. py-spidev `xfer2` is limited to 4096 bytes, which is
too small even for a 64×64 frame plus its command byte.

The packets are 4097 bytes at 64×64 and 16385 bytes at 128×128. The kernel's
default `spidev.bufsiz` is commonly 4096, so configure `spidev.bufsiz=32768`
on the single line in `/boot/firmware/cmdline.txt` (or the system's active
kernel command-line file) and reboot before running either size. The host
fails before starting SPI if the reported limit is too small or unavailable;
it does not split the frame into smaller transfers.

The ready input uses `gpiozero.DigitalInputDevice` with `LGPIOFactory(chip=0)`
so Raspberry Pi 5 uses the current gpiozero/lgpio backend. Install `gpiozero`,
`lgpio`, and `spidev` on the Pi. The mock host checks can be run on the
development machine with `python -m unittest sw.tests.test_zero7_host`.

The SPI transfer API details were checked against the upstream
[py-spidev implementation](https://github.com/doceme/py-spidev/blob/master/spidev_module.c)
and Raspberry Pi's [GPIO usage guidance](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-006553-WP-2-A%20history%20of%20GPIO%20usage%20on%20Raspberry%20Pi%20devices%2C%20and%20current%20best%20practices.pdf).
