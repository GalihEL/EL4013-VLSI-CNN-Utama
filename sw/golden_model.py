import os
import numpy as np

# ==============================================================================
# KONFIGURASI ARSITEKTUR (BRAM-Aware Dual-Mode CNN)
# ==============================================================================
IMG_H = 8          # Pakai 8x8 dulu untuk simulasi RTL cepat (ubah ke 64 untuk full)
IMG_W = 8
SHIFT = 7          # Arithmetic right shift (>>> 7) untuk re-quantization ke INT8
OUT_DIR = "test_vectors"

os.makedirs(OUT_DIR, exist_ok=True)


def to_hex(val, bits=8):
    """Konversi integer bertanda (signed) ke format hex two's complement untuk Verilog."""
    mask = (1 << bits) - 1
    return f"{int(val) & mask:0{bits // 4}x}"


def save_hex(filename, array, bits=8):
    """Simpan array NumPy (di-flatten) ke file .hex (1 baris = 1 data untuk $readmemh)."""
    path = os.path.join(OUT_DIR, filename)
    flat = array.flatten()
    with open(path, "w") as f:
        for v in flat:
            f.write(to_hex(v, bits) + "\n")
    print(f"[SAVED] {path} ({len(flat)} entries, {bits}-bit)")


def conv2d_int8(ifmap, weights, bias, apply_relu=True, shift=SHIFT):
    """
    Bit-exact INT8 2D Convolution (Kernel 3x3, Stride 1, Zero-Padding 1).
    - ifmap   : (C_in, H, W) int8
    - weights : (C_out, C_in, 3, 3) int8
    - bias    : (C_out,) int32
    - return  : (C_out, H, W) int8
    """
    c_in, h, w = ifmap.shape
    c_out = weights.shape[0]

    # Zero-padding 1 pada H dan W
    padded = np.pad(ifmap, ((0, 0), (1, 1), (1, 1)), mode="constant", constant_values=0)
    ofmap = np.zeros((c_out, h, w), dtype=np.int8)

    for co in range(c_out):
        for r in range(h):
            for c in range(w):
                # Akumulator 32-bit dimulai dari bias
                acc = np.int32(bias[co])
                for ci in range(c_in):
                    window = padded[ci, r:r+3, c:c+3].astype(np.int32)
                    kern = weights[co, ci].astype(np.int32)
                    acc += np.sum(window * kern, dtype=np.int32)

                # Arithmetic right shift (sama dengan >>> SHIFT di Verilog)
                scaled = int(acc) >> shift

                # Aktivasi ReLU & Saturasi ke INT8
                if apply_relu:
                    if scaled < 0:
                        scaled = 0
                    elif scaled > 127:
                        scaled = 127
                else:
                    if scaled < -128:
                        scaled = -128
                    elif scaled > 127:
                        scaled = 127

                ofmap[co, r, c] = np.int8(scaled)

    return ofmap


def generate_unit_test_mac():
    """
    Test vector khusus untuk Orang 2 (Unit Test MAC 3x3 + ReLU).
    Menghasilkan 10 kasus uji acak: 9 piksel, 9 bobot, 1 bias -> output acc & int8.
    """
    rng = np.random.default_rng(42)
    n_cases = 10
    pixels_all, weights_all, bias_all, expected_all = [], [], [], []

    for _ in range(n_cases):
        p = rng.integers(-128, 128, size=9, dtype=np.int8)
        w = rng.integers(-64, 64, size=9, dtype=np.int8)
        b = rng.integers(-500, 500, size=1, dtype=np.int32)[0]

        acc = int(b) + int(np.sum(p.astype(np.int32) * w.astype(np.int32)))
        out = max(0, min(127, acc >> SHIFT))  # ReLU + saturasi

        pixels_all.append(p)
        weights_all.append(w)
        bias_all.append(b)
        expected_all.append(out)

    save_hex("unit_mac_pixels.hex", np.array(pixels_all), bits=8)
    save_hex("unit_mac_weights.hex", np.array(weights_all), bits=8)
    save_hex("unit_mac_bias.hex", np.array(bias_all), bits=32)
    save_hex("unit_mac_expected.hex", np.array(expected_all), bits=8)


def run_full_model(mode_name, seed):
    """
    Menjalankan Golden Model 3-Layer (1->8->8->1) dan mengekspor bobot serta
    feature map acuan untuk Mode 0 (Denoising) atau Mode 1 (Deblurring).
    """
    print(f"\n--- Generating Golden Model: {mode_name.upper()} ({IMG_H}x{IMG_W}) ---")
    rng = np.random.default_rng(seed)

    # 1. Input gambar sintetis (1, H, W) dalam INT8
    img_in = rng.integers(-100, 100, size=(1, IMG_H, IMG_W), dtype=np.int8)

    # 2. Bobot & Bias INT8/INT32 (nanti tinggal diganti bobot hasil training PyTorch)
    w1 = rng.integers(-32, 32, size=(8, 1, 3, 3), dtype=np.int8)
    b1 = rng.integers(-256, 256, size=(8,), dtype=np.int32)

    w2 = rng.integers(-16, 16, size=(8, 8, 3, 3), dtype=np.int8)
    b2 = rng.integers(-256, 256, size=(8,), dtype=np.int32)

    w3 = rng.integers(-16, 16, size=(1, 8, 3, 3), dtype=np.int8)
    b3 = rng.integers(-256, 256, size=(1,), dtype=np.int32)

    # 3. Forward Pass (Bit-Exact)
    f1 = conv2d_int8(img_in, w1, b1, apply_relu=True)
    f2 = conv2d_int8(f1, w2, b2, apply_relu=True)
    out = conv2d_int8(f2, w3, b3, apply_relu=False)

    # 4. Ekspor ke file .hex untuk Verilog Testbench & Weight BRAM
    prefix = f"{mode_name}"
    save_hex(f"{prefix}_input.hex", img_in, bits=8)
    save_hex(f"{prefix}_w1.hex", w1, bits=8)
    save_hex(f"{prefix}_b1.hex", b1, bits=32)
    save_hex(f"{prefix}_w2.hex", w2, bits=8)
    save_hex(f"{prefix}_b2.hex", b2, bits=32)
    save_hex(f"{prefix}_w3.hex", w3, bits=8)
    save_hex(f"{prefix}_b3.hex", b3, bits=32)

    save_hex(f"{prefix}_conv1_out.hex", f1, bits=8)
    save_hex(f"{prefix}_conv2_out.hex", f2, bits=8)
    save_hex(f"{prefix}_conv3_out.hex", out, bits=8)


if __name__ == "__main__":
    generate_unit_test_mac()
    run_full_model(mode_name="mode0_denoise", seed=101)
    run_full_model(mode_name="mode1_deblur", seed=202)
    print("\nSelesai! Semua test vector siap dipakai di testbench Verilog.")