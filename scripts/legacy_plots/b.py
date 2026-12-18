import os
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

os.makedirs("diagrams", exist_ok=True)

# ==============================================================================
# HELPER: DRAW CLEAN DIAGRAMS WITH MATPLOTLIB
# ==============================================================================
def draw_box(ax, x, y, w, h, text, fc="#EFF6FF", ec="#2563EB", tc="#0F172A", fontsize=9.5, bold=True, lw=1.6):
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                         facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3)
    ax.add_patch(box)
    ax.text(x + w/2, y + h/2, text, ha="center", va="center", fontsize=fontsize,
            fontweight="bold" if bold else "normal", color=tc, zorder=4, family="sans-serif")

def draw_arrow(ax, x1, y1, x2, y2, label="", color="#334155", ls="-", lw=1.6, rad=0.0, lx=None, ly=None, fontsize=8):
    arrow = FancyArrowPatch((x1, y1), (x2, y2),
                            connectionstyle=f"arc3,rad={rad}",
                            arrowstyle="-|>,head_length=6,head_width=3.5",
                            color=color, linestyle=ls, linewidth=lw, zorder=5)
    ax.add_patch(arrow)
    if label:
        mx = lx if lx is not None else (x1 + x2) / 2
        my = ly if ly is not None else (y1 + y2) / 2
        ax.text(mx, my, label, ha="center", va="center", fontsize=fontsize,
                color=color, fontweight="bold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.88))

# --- DIAGRAM 1: TOP-LEVEL ARCHITECTURE ---
fig, ax = plt.subplots(figsize=(10.5, 4.6), dpi=220)
ax.set_xlim(0, 12.5)
ax.set_ylim(0, 5.5)
ax.axis("off")

# Containers
host_bg = FancyBboxPatch((0.2, 0.3), 2.7, 4.9, boxstyle="round,pad=0.05,rounding_size=0.18",
                         facecolor="#F1F5F9", edgecolor="#64748B", linewidth=1.6, zorder=1)
ax.add_patch(host_bg)
ax.text(1.55, 4.95, "Raspberry Pi 5 / PC (Host)", ha="center", va="center", fontsize=10, fontweight="bold", color="#1E293B")

fpga_bg = FancyBboxPatch((3.6, 0.3), 8.7, 4.9, boxstyle="round,pad=0.05,rounding_size=0.18",
                         facecolor="#F8FAFC", edgecolor="#1E3A8A", linewidth=2.0, zorder=1)
ax.add_patch(fpga_bg)
ax.text(7.95, 4.95, "ZERO7 FPGA (Spartan-7 XC7S25) — BRAM-Aware CNN Accelerator", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#1E3A8A")

# Host boxes
draw_box(ax, 0.45, 3.65, 2.2, 0.85, "Input Image\n(64×64 Grayscale INT8)", fc="#DBEAFE", ec="#2563EB")
draw_box(ax, 0.45, 2.15, 2.2, 0.85, "Mode Select\n(0: Denoise | 1: Deblur)", fc="#FEF3C7", ec="#D97706")
draw_box(ax, 0.45, 0.65, 2.2, 0.85, "Restored Output\n(64×64 Grayscale INT8)", fc="#DCFCE7", ec="#16A34A")

# FPGA boxes
draw_box(ax, 4.0, 3.65, 2.2, 0.85, "Line Buffer 3×3\n(Streaming Window)", fc="#DBEAFE", ec="#2563EB")
draw_box(ax, 4.0, 2.15, 2.2, 0.85, "Dual-Mode Weight\n& Bias BRAM (~1.5 KB)", fc="#F3E8FF", ec="#7C3AED")
draw_box(ax, 4.0, 0.65, 2.2, 0.85, "Top-Level FSM\nController", fc="#FEF3C7", ec="#D97706")

draw_box(ax, 7.1, 2.85, 2.3, 1.05, "Shared Conv PE\n(MAC 3×3 + ReLU & Sat)\nINT8 × INT8 → INT32", fc="#FEE2E2", ec="#DC2626")
draw_box(ax, 9.8, 0.65, 2.2, 0.95, "Tiled Feature-Map\nBRAM Buffer\n(Ping-Pong)", fc="#DCFCE7", ec="#16A34A")

# Arrows
draw_arrow(ax, 2.65, 4.07, 4.0, 4.07, "Stream 8-bit", color="#1D4ED8", ly=4.32)
draw_arrow(ax, 2.65, 2.57, 4.0, 1.07, "mode_sel", color="#B45309", rad=0.12, lx=3.25, ly=1.65)
draw_arrow(ax, 6.2, 4.07, 7.1, 3.55, "9 Piksel", color="#1D4ED8", lx=6.62, ly=4.05)
draw_arrow(ax, 6.2, 2.57, 7.1, 3.15, "9 Bobot+Bias", color="#6D28D9", lx=6.62, ly=2.62)
draw_arrow(ax, 9.4, 3.37, 10.9, 1.6, "Feature Map\nINT8", color="#15803D", rad=-0.22, lx=10.85, ly=2.85)
# Feedback loop L2/L3
ax.plot([9.8, 8.2, 8.2, 5.1, 5.1], [1.35, 1.35, 2.0, 2.0, 3.65], color="#0D9488", lw=1.6, zorder=2)
draw_arrow(ax, 5.1, 3.45, 5.1, 3.65, "", color="#0D9488")
ax.text(7.8, 2.0, "Iterasi Layer 2 & 3 (Data Reuse)", ha="center", va="center", fontsize=8, fontweight="bold", color="#0F766E",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#0D9488", lw=0.8))
# Output back to host
ax.plot([10.9, 10.9, 1.55, 1.55], [0.65, 0.12, 0.12, 0.65], color="#15803D", lw=1.8, zorder=2)
draw_arrow(ax, 1.55, 0.45, 1.55, 0.65, "", color="#15803D")
ax.text(6.2, 0.12, "Restored Image (INT8 Stream)", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#15803D",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"))
# Control dashed
draw_arrow(ax, 5.1, 1.5, 5.1, 2.15, "addr, mode", color="#64748B", ls="--", lw=1.3, lx=4.45, ly=1.82)
draw_arrow(ax, 6.2, 1.07, 9.8, 1.07, "wr_en / rd_addr", color="#64748B", ls="--", lw=1.3, ly=0.88)
draw_arrow(ax, 6.2, 1.25, 8.25, 2.85, "apply_relu", color="#64748B", ls="--", lw=1.3, rad=-0.1, lx=7.1, ly=1.7)

plt.tight_layout(pad=0.2)
plt.savefig("diagrams/1_top_level.png", dpi=220, transparent=True)
plt.close()

# --- DIAGRAM 2: DATAPATH CONV PE ---
fig, ax = plt.subplots(figsize=(10.5, 3.8), dpi=220)
ax.set_xlim(0, 12.2)
ax.set_ylim(0, 4.4)
ax.axis("off")

# Submodule boxes
m_bg = FancyBboxPatch((2.15, 0.4), 4.15, 3.6, boxstyle="round,pad=0.04,rounding_size=0.15",
                      facecolor="#FEF2F2", edgecolor="#DC2626", linewidth=1.6, zorder=1)
ax.add_patch(m_bg)
ax.text(4.22, 3.78, "Submodul 1: mac_3x3.v", ha="center", va="center", fontsize=9.5, fontweight="bold", color="#991B1B")

r_bg = FancyBboxPatch((6.7, 0.4), 5.3, 3.6, boxstyle="round,pad=0.04,rounding_size=0.15",
                      facecolor="#FFFBEB", edgecolor="#D97706", linewidth=1.6, zorder=1)
ax.add_patch(r_bg)
ax.text(9.35, 3.78, "Submodul 2: relu_sat.v + Output Reg", ha="center", va="center", fontsize=9.5, fontweight="bold", color="#92400E")

draw_box(ax, 0.15, 2.85, 1.65, 0.75, "9 Piksel (p0..p8)\nSigned INT8", fc="#DBEAFE", ec="#2563EB", fontsize=8.8)
draw_box(ax, 0.15, 1.85, 1.65, 0.75, "9 Bobot (w0..w8)\nSigned INT8", fc="#F3E8FF", ec="#7C3AED", fontsize=8.8)
draw_box(ax, 0.15, 0.75, 1.65, 0.75, "Bias (b)\nSigned INT32", fc="#FEF3C7", ec="#D97706", fontsize=8.8)

draw_box(ax, 2.35, 2.05, 1.7, 1.25, "9× Signed Mult\n8b × 8b → 16b\n[DSP48E1]", fc="#FEE2E2", ec="#DC2626", fontsize=8.8)
draw_box(ax, 4.45, 1.45, 1.65, 1.35, "Adder Tree\n+ Bias\nAcc 32-bit\n(No Overflow)", fc="#FEE2E2", ec="#DC2626", fontsize=8.8)

draw_box(ax, 6.9, 1.65, 1.45, 1.0, "Arith. Shift\n(acc >>> 7)\n÷ 128", fc="#FFEDD5", ec="#EA580C", fontsize=8.8)
draw_box(ax, 8.65, 1.65, 1.55, 1.0, "ReLU & Clamp\nRelu: [0..127]\nLin: [-128..127]", fc="#DCFCE7", ec="#16A34A", fontsize=8.5)
draw_box(ax, 10.45, 1.65, 1.4, 1.0, "Output Reg\n(1 Clock)\npe_out[7:0]", fc="#DCFCE7", ec="#15803D", fontsize=8.8)

draw_arrow(ax, 1.8, 3.22, 2.35, 2.9, "", color="#2563EB")
draw_arrow(ax, 1.8, 2.22, 2.35, 2.45, "", color="#7C3AED")
draw_arrow(ax, 1.8, 1.12, 4.45, 1.75, "INT32", color="#D97706", lx=3.2, ly=1.18)
draw_arrow(ax, 4.05, 2.65, 4.45, 2.3, "9×16b", color="#DC2626", lx=4.25, ly=2.85)
draw_arrow(ax, 6.1, 2.15, 6.9, 2.15, "acc[31:0]", color="#991B1B", ly=2.45)
draw_arrow(ax, 8.35, 2.15, 8.65, 2.15, "", color="#EA580C")
draw_arrow(ax, 10.2, 2.15, 10.45, 2.15, "", color="#16A34A")

# apply_relu control
draw_box(ax, 8.65, 0.6, 1.55, 0.55, "apply_relu (1b)", fc="#F1F5F9", ec="#64748B", fontsize=8.2)
draw_arrow(ax, 9.42, 1.15, 9.42, 1.65, "", color="#64748B", ls="--")

plt.tight_layout(pad=0.15)
plt.savefig("diagrams/2_conv_pe.png", dpi=220, transparent=True)
plt.close()

# --- DIAGRAM 3: LINE BUFFER & WEIGHT ROM ---
fig, ax = plt.subplots(figsize=(10.5, 3.9), dpi=220)
ax.set_xlim(0, 12.6)
ax.set_ylim(0, 4.6)
ax.axis("off")

lb_bg = FancyBboxPatch((0.15, 0.3), 6.95, 4.05, boxstyle="round,pad=0.04,rounding_size=0.15",
                       facecolor="#F8FAFC", edgecolor="#1E3A8A", linewidth=1.6, zorder=1)
ax.add_patch(lb_bg)
ax.text(3.62, 4.12, "Line Buffer 3×3 (line_buffer_3x3.v)", ha="center", va="center", fontsize=9.5, fontweight="bold", color="#1E3A8A")

rom_bg = FancyBboxPatch((7.4, 0.3), 5.05, 4.05, boxstyle="round,pad=0.04,rounding_size=0.15",
                        facecolor="#FAF5FF", edgecolor="#7C3AED", linewidth=1.6, zorder=1)
ax.add_patch(rom_bg)
ax.text(9.92, 4.12, "Dual-Mode Weight BRAM (weight_rom_dual.v)", ha="center", va="center", fontsize=9.5, fontweight="bold", color="#6D28D9")

# Line Buffer internals
draw_box(ax, 0.35, 3.05, 1.35, 0.75, "pixel_in [7:0]\n(Stream 1/clk)", fc="#DBEAFE", ec="#2563EB", fontsize=8.3)
draw_box(ax, 2.15, 1.95, 1.85, 0.7, "Line Buffer 0 (FIFO)\nPanjang = IMG_W", fc="#DCFCE7", ec="#16A34A", fontsize=8.3)
draw_box(ax, 2.15, 0.9, 1.85, 0.7, "Line Buffer 1 (FIFO)\nPanjang = IMG_W", fc="#DCFCE7", ec="#16A34A", fontsize=8.3)

draw_box(ax, 4.65, 3.05, 2.2, 0.65, "SR Bawah: [w20 | w21 | w22]", fc="#FEF3C7", ec="#D97706", fontsize=8.2)
draw_box(ax, 4.65, 1.98, 2.2, 0.65, "SR Tengah: [w10 | w11 | w12]", fc="#FEF3C7", ec="#D97706", fontsize=8.2)
draw_box(ax, 4.65, 0.92, 2.2, 0.65, "SR Atas: [w00 | w01 | w02]", fc="#FEF3C7", ec="#D97706", fontsize=8.2)

draw_arrow(ax, 1.7, 3.4, 4.65, 3.4, "", color="#2563EB")
ax.plot([1.92, 1.92, 2.15], [3.4, 2.3, 2.3], color="#2563EB", lw=1.6)
draw_arrow(ax, 2.0, 2.3, 2.15, 2.3, "", color="#2563EB")
draw_arrow(ax, 4.0, 2.3, 4.65, 2.3, "", color="#16A34A")
ax.plot([4.3, 4.3, 2.0, 2.0, 2.15], [2.3, 1.75, 1.75, 1.25, 1.25], color="#16A34A", lw=1.5)
draw_arrow(ax, 2.05, 1.25, 2.15, 1.25, "", color="#16A34A")
draw_arrow(ax, 4.0, 1.25, 4.65, 1.25, "", color="#16A34A")
ax.text(1.1, 1.15, "row >= 2 &\ncol >= 2\n→ window_valid", ha="center", va="center", fontsize=7.8, fontweight="bold", color="#475569",
        bbox=dict(boxstyle="round,pad=0.2", fc="#F1F5F9", ec="#94A3B8"))

# Weight ROM internals
draw_box(ax, 7.6, 2.0, 1.0, 0.7, "w_addr\nb_addr", fc="#DBEAFE", ec="#2563EB", fontsize=8.2)
draw_box(ax, 8.95, 2.85, 1.6, 0.85, "ROM Mode 0\nDenoising\n(~737 Byte)", fc="#F3E8FF", ec="#7C3AED", fontsize=8.2)
draw_box(ax, 8.95, 1.25, 1.6, 0.85, "ROM Mode 1\nDeblurring\n(~737 Byte)", fc="#F3E8FF", ec="#7C3AED", fontsize=8.2)
draw_box(ax, 10.9, 1.85, 1.35, 1.0, "MUX 2:1\n→ weight_out\n→ bias_out", fc="#FEE2E2", ec="#DC2626", fontsize=8.0)
draw_box(ax, 10.85, 0.55, 1.45, 0.6, "mode_sel (1b)", fc="#FEF3C7", ec="#D97706", fontsize=8.2)

draw_arrow(ax, 8.6, 2.5, 8.95, 3.2, "", color="#7C3AED")
draw_arrow(ax, 8.6, 2.2, 8.95, 1.7, "", color="#7C3AED")
draw_arrow(ax, 10.55, 3.25, 10.9, 2.55, "", color="#7C3AED")
draw_arrow(ax, 10.55, 1.65, 10.9, 2.15, "", color="#7C3AED")
draw_arrow(ax, 11.57, 1.15, 11.57, 1.85, "", color="#D97706", ls="--")

plt.tight_layout(pad=0.15)
plt.savefig("diagrams/3_memory_blocks.png", dpi=220, transparent=True)
plt.close()

# --- DIAGRAM 4: FSM CONTROLLER ---
fig, ax = plt.subplots(figsize=(10.5, 3.0), dpi=220)
ax.set_xlim(0, 12.0)
ax.set_ylim(0, 3.4)
ax.axis("off")

states = [
    (1.2, 1.7, "S_IDLE\nTunggu start\nLatch mode", "#F1F5F9", "#475569"),
    (4.3, 1.7, "S_LOAD_W\nMuat 9 bobot\n+ 1 bias (9 clk)", "#DBEAFE", "#2563EB"),
    (7.5, 1.7, "S_RUN\nStream LineBuf\n→ Conv PE → BRAM", "#FEE2E2", "#DC2626"),
    (10.6, 1.7, "S_DONE\ndone = 1\n(1 clock)", "#DCFCE7", "#16A34A"),
]
for cx, cy, txt, fc, ec in states:
    ell = patches.Ellipse((cx, cy), 2.15, 1.45, facecolor=fc, edgecolor=ec, linewidth=2.0, zorder=3)
    ax.add_patch(ell)
    ax.text(cx, cy, txt, ha="center", va="center", fontsize=8.6, fontweight="bold", color="#0F172A", zorder=4)

draw_arrow(ax, 1.2, 3.15, 1.2, 2.45, "rst_n == 0", color="#DC2626", ls="--", lx=1.95, ly=2.95)
draw_arrow(ax, 2.28, 1.7, 3.22, 1.7, "start == 1", color="#1E293B", ly=2.05)
draw_arrow(ax, 5.38, 1.7, 6.42, 1.7, "load_cnt == 9", color="#1D4ED8", ly=2.05)
draw_arrow(ax, 8.58, 1.7, 9.52, 1.7, "wr_addr ==\nTOTAL_OUT-1", color="#B91C1C", ly=2.18)
# Loop back S_DONE -> S_IDLE
draw_arrow(ax, 10.6, 0.95, 1.2, 0.95, "Setelah 1 clock (kembali IDLE)", color="#15803D", rad=0.18, lx=5.9, ly=0.22)
# Self loop S_RUN
draw_arrow(ax, 7.1, 2.42, 7.9, 2.42, "pe_valid & belum selesai", color="#DC2626", rad=-0.65, lx=7.5, ly=3.12)

plt.tight_layout(pad=0.1)
plt.savefig("diagrams/4_fsm.png", dpi=220, transparent=True)
plt.close()

# --- DIAGRAM 5: BRAM BAR CHART (SLIDE 2) ---
fig, ax = plt.subplots(figsize=(5.0, 2.9), dpi=220)
labels = ["Kapasitas BRAM\nXC7S25", "Baseline 2× FM\n(128×128×8 INT8)", "Dual-Mode Weights\n(Model A + B)"]
values = [202.5, 256.0, 1.5]
colors = ["#2563EB", "#DC2626", "#16A34A"]
bars = ax.bar(labels, values, color=colors, width=0.52, edgecolor="#0F172A", linewidth=0.8)
ax.axhline(202.5, color="#1E3A8A", linestyle="--", linewidth=1.2, alpha=0.8)
ax.set_ylabel("Memori (KB)", fontsize=9, fontweight="bold", color="#1E293B")
ax.set_ylim(0, 305)
ax.set_title("Perbandingan Kebutuhan Memori vs BRAM XC7S25", fontsize=9.5, fontweight="bold", color="#0F172A", pad=8)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.tick_params(axis="both", labelsize=8)
for bar, val in zip(bars, values):
    ax.text(bar.get_x() + bar.get_width()/2, val + 8, f"{val:.1f} KB", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#0F172A")
plt.tight_layout(pad=0.3)
plt.savefig("diagrams/5_bram_chart.png", dpi=220, transparent=True)
plt.close()

# ==============================================================================
# BUILD PPTX DECK (16:9 WIDESCREEN)
# ==============================================================================
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank_layout = prs.slide_layouts[6]

# Palette
C_NAVY   = RGBColor(15, 23, 42)     # #0F172A
C_BLUE   = RGBColor(30, 58, 138)    # #1E3A8A
C_ACCENT = RGBColor(37, 99, 235)    # #2563EB
C_TEAL   = RGBColor(13, 148, 136)   # #0D9488
C_AMBER  = RGBColor(217, 119, 6)    # #D97706
C_RED    = RGBColor(220, 38, 38)    # #DC2626
C_GREEN  = RGBColor(22, 163, 74)    # #16A34A
C_BG     = RGBColor(248, 250, 252)  # #F8FAFC
C_WHITE  = RGBColor(255, 255, 255)
C_BORDER = RGBColor(203, 213, 225)  # #CBD5E1
C_TEXT   = RGBColor(30, 41, 59)     # #1E293B
C_MUTED  = RGBColor(100, 116, 139)  # #64748B
C_CODEBG = RGBColor(15, 23, 42)
C_CODETX = RGBColor(226, 232, 240)

def set_bg(slide, color=C_BG):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color

def add_header(slide, title, subtitle, slide_num):
    set_bg(slide, C_BG)
    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.12))
    bar.fill.solid(); bar.fill.fore_color.rgb = C_ACCENT; bar.line.fill.background()

    # Title
    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.25), Inches(11.5), Inches(0.55))
    tf = tb.text_frame; tf.word_wrap = True; tf.margin_left = tf.margin_top = 0
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = "Calibri"; p.font.size = Pt(24); p.font.bold = True; p.font.color.rgb = C_NAVY

    # Subtitle
    stb = slide.shapes.add_textbox(Inches(0.55), Inches(0.75), Inches(11.5), Inches(0.32))
    stf = stb.text_frame; stf.word_wrap = True; stf.margin_left = stf.margin_top = 0
    sp = stf.paragraphs[0]
    sp.text = subtitle
    sp.font.name = "Calibri"; sp.font.size = Pt(12); sp.font.color.rgb = C_MUTED

    # Divider line
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(1.12), Inches(12.23), Inches(0.02))
    line.fill.solid(); line.fill.fore_color.rgb = C_BORDER; line.line.fill.background()

    # Footer
    ft = slide.shapes.add_textbox(Inches(0.55), Inches(7.12), Inches(9.0), Inches(0.28))
    fp = ft.text_frame.paragraphs[0]
    fp.text = "BRAM-Aware Reconfigurable CNN Accelerator | Spartan-7 XC7S25 (ZERO7) — LSI Design Contest 2027"
    fp.font.name = "Calibri"; fp.font.size = Pt(9.5); fp.font.color.rgb = C_MUTED

    nt = slide.shapes.add_textbox(Inches(11.8), Inches(7.12), Inches(0.98), Inches(0.28))
    np_ = nt.text_frame.paragraphs[0]
    np_.text = f"{slide_num} / 12"
    np_.alignment = PP_ALIGN.RIGHT
    np_.font.name = "Calibri"; np_.font.size = Pt(9.5); np_.font.bold = True; np_.font.color.rgb = C_BLUE

def add_card(slide, x, y, w, h, title=None, bullets=None, accent=C_ACCENT, fc=C_WHITE, title_size=13.5, body_size=11.5):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.adjustments[0] = 0.04
    card.fill.solid(); card.fill.fore_color.rgb = fc
    card.line.color.rgb = C_BORDER; card.line.width = Pt(1)

    if accent is not None:
        strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(0.08), Inches(h))
        strip.fill.solid(); strip.fill.fore_color.rgb = accent; strip.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(x + 0.2), Inches(y + 0.12), Inches(w - 0.32), Inches(h - 0.22))
    tf = tb.text_frame; tf.word_wrap = True; tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
    first = True
    if title:
        p = tf.paragraphs[0]
        p.text = title
        p.font.name = "Calibri"; p.font.size = Pt(title_size); p.font.bold = True; p.font.color.rgb = C_NAVY
        p.space_after = Pt(5)
        first = False
    if bullets:
        for b in bullets:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            if isinstance(b, tuple):
                r1 = p.add_run(); r1.text = "• " + b[0] + " "
                r1.font.name = "Calibri"; r1.font.size = Pt(body_size); r1.font.bold = True; r1.font.color.rgb = C_NAVY
                r2 = p.add_run(); r2.text = b[1]
                r2.font.name = "Calibri"; r2.font.size = Pt(body_size); r2.font.color.rgb = C_TEXT
            else:
                p.text = "• " + b
                p.font.name = "Calibri"; p.font.size = Pt(body_size); p.font.color.rgb = C_TEXT
            p.space_after = Pt(4)

def add_table(slide, x, y, w, h, headers, rows, col_widths=None, font_size=10.5):
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    if col_widths:
        for idx, cw in enumerate(col_widths):
            tbl.columns[idx].width = Inches(cw)
    for c_idx, h_text in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid(); cell.fill.fore_color.rgb = C_BLUE
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = h_text
        p.font.name = "Calibri"; p.font.size = Pt(font_size); p.font.bold = True; p.font.color.rgb = C_WHITE
    for r_idx, row in enumerate(rows):
        bg_c = C_WHITE if r_idx % 2 == 0 else RGBColor(241, 245, 249)
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx + 1, c_idx)
            cell.fill.solid(); cell.fill.fore_color.rgb = bg_c
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.name = "Calibri"; p.font.size = Pt(font_size)
            p.font.bold = (c_idx == 0)
            p.font.color.rgb = C_NAVY if c_idx == 0 else C_TEXT

# ==============================================================================
# SLIDE 1: TITLE SLIDE
# ==============================================================================
s1 = prs.slides.add_slide(blank_layout)
set_bg(s1, C_NAVY)
# Geometric accent strip
acc1 = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.35), Inches(7.5))
acc1.fill.solid(); acc1.fill.fore_color.rgb = C_ACCENT; acc1.line.fill.background()
acc2 = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.35), Inches(0), Inches(0.08), Inches(7.5))
acc2.fill.solid(); acc2.fill.fore_color.rgb = C_TEAL; acc2.line.fill.background()

# Badge
badge = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.95), Inches(0.9), Inches(5.3), Inches(0.45))
badge.adjustments[0] = 0.4
badge.fill.solid(); badge.fill.fore_color.rgb = RGBColor(30, 58, 138); badge.line.color.rgb = C_ACCENT
bp = badge.text_frame.paragraphs[0]
bp.text = "LSI DESIGN CONTEST 2027  •  CLASS 2 (ZERO7)  •  LEVEL 3"
bp.alignment = PP_ALIGN.CENTER
bp.font.name = "Calibri"; bp.font.size = Pt(11); bp.font.bold = True; bp.font.color.rgb = RGBColor(147, 197, 253)

# Main Title
tt = s1.shapes.add_textbox(Inches(0.95), Inches(1.65), Inches(11.4), Inches(2.0))
ttf = tt.text_frame; ttf.word_wrap = True
tp = ttf.paragraphs[0]
tp.text = "A BRAM-Aware Reconfigurable CNN Accelerator\nfor Dual-Mode Image Restoration on Spartan-7 FPGA"
tp.font.name = "Calibri"; tp.font.size = Pt(34); tp.font.bold = True; tp.font.color.rgb = C_WHITE

# Subtitle
st = s1.shapes.add_textbox(Inches(0.95), Inches(3.55), Inches(10.5), Inches(0.75))
stf = st.text_frame; stf.word_wrap = True
stp = stf.paragraphs[0]
stp.text = "Progres Desain Arsitektur, Building Blocks, Implementasi RTL (Verilog), Testbench & Estimasi Synthesis FPGA"
stp.font.name = "Calibri"; stp.font.size = Pt(16); stp.font.color.rgb = RGBColor(203, 213, 225)

# Team Box
team_card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.95), Inches(4.65), Inches(11.4), Inches(1.95))
team_card.adjustments[0] = 0.06
team_card.fill.solid(); team_card.fill.fore_color.rgb = RGBColor(30, 41, 59)
team_card.line.color.rgb = RGBColor(71, 85, 105)
tct = s1.shapes.add_textbox(Inches(1.2), Inches(4.82), Inches(10.9), Inches(1.65))
tctf = tct.text_frame; tctf.word_wrap = True
p0 = tctf.paragraphs[0]
p0.text = "TIM PROYEK VLSI (3 ANGGOTA)  —  Deadline: 1 Desember 2026  |  Presentasi Kelas: 3 Desember 2026"
p0.font.name = "Calibri"; p0.font.size = Pt(12); p0.font.bold = True; p0.font.color.rgb = RGBColor(56, 189, 248)
p0.space_after = Pt(8)
for line_txt in [
    "• Orang 1: [Nama / NIM] — Arsitektur Top-Level, Golden Model Python (INT8), & Generator Test Vector",
    "• Orang 2: [Nama / NIM] — RTL Compute Engine (mac_3x3, relu_sat, conv_pe) & Testbench Verifikasi",
    "• Orang 3: [Nama / NIM] — RTL Memory (line_buffer_3x3, weight_rom_dual), FSM Controller, & Dokumentasi Slide",
]:
    pr = tctf.add_paragraph()
    pr.text = line_txt
    pr.font.name = "Calibri"; pr.font.size = Pt(12.5); pr.font.color.rgb = C_WHITE; pr.space_after = Pt(4)

# ==============================================================================
# SLIDE 2: LATAR BELAKANG & RESEARCH PROBLEM
# ==============================================================================
s2 = prs.slides.add_slide(blank_layout)
add_header(s2, "Latar Belakang & Research Problem", "Mengatasi keterbatasan memori BRAM pada Spartan-7 XC7S25 untuk restorasi citra dual-mode", 2)

add_card(s2, 0.55, 1.35, 6.75, 2.55, "Masalah Utama: Bottleneck BRAM pada FPGA Kelas Kecil", [
    ("Target Hardware:", "ZERO7 FPGA (AMD Spartan-7 XC7S25CSGA225-1) hanya memiliki 1.620 Kb BRAM (~202,5 KB) dan 80 DSP48E1."),
    ("Kebutuhan Memori CNN:", "Selain bobot, CNN menyimpan intermediate feature map antar-layer. Dua feature map 128×128×8 INT8 butuh 256 KiB (> kapasitas total BRAM!)."),
    ("Rumusan Masalah:", "Bagaimana merancang akselerator CNN yang dapat menjalankan 2 tugas (Denoising & Deblurring) secara hemat BRAM melalui data reuse dan streaming?"),
], accent=C_RED)

add_card(s2, 0.55, 4.15, 6.75, 2.75, "Solusi & Kontribusi Desain VLSI yang Diusulkan", [
    ("1. Shared Convolution Engine:", "Satu mesin konvolusi 3×3 dipakai bergantian untuk 3 layer dan 2 mode tugas (Denoising & Deblurring) tanpa re-synthesis bitstream."),
    ("2. BRAM-Aware Dataflow:", "Menggunakan Line Buffer 3×3 (streaming) dan Tiled Feature-Map Buffer agar kebutuhan memori jauh di bawah baseline full-buffering."),
    ("3. Hardware-Accuracy Trade-off:", "Evaluasi kuantitatif kuantisasi INT8 (PSNR/SSIM) terhadap efisiensi LUT, FF, DSP, BRAM, dan latency."),
], accent=C_TEAL)

# Right side chart card
chart_box = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.55), Inches(1.35), Inches(5.23), Inches(4.05))
chart_box.adjustments[0] = 0.04; chart_box.fill.solid(); chart_box.fill.fore_color.rgb = C_WHITE; chart_box.line.color.rgb = C_BORDER
s2.shapes.add_picture("diagrams/5_bram_chart.png", Inches(7.65), Inches(1.45), width=Inches(5.03))

add_card(s2, 7.55, 5.55, 5.23, 1.35, "Catatan Validasi Ilmiah (Hipotesis)", [
    "Penghematan BRAM, performa real-time, dan novelty akan divalidasi secara objektif lewat laporan Vivado (Baseline vs Proposed) dan pengukuran board ZERO7.",
], accent=C_AMBER, body_size=10.8)

# ==============================================================================
# SLIDE 3: ARSITEKTUR TOP-LEVEL
# ==============================================================================
s3 = prs.slides.add_slide(blank_layout)
add_header(s3, "Arsitektur Top-Level & Pembagian Sistem", "Kolaborasi Raspberry Pi 5 (Host I/O) dan ZERO7 FPGA (Full CNN Inference Accelerator)", 3)

diag_card = s3.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(1.3), Inches(12.23), Inches(4.2))
diag_card.adjustments[0] = 0.03; diag_card.fill.solid(); diag_card.fill.fore_color.rgb = C_WHITE; diag_card.line.color.rgb = C_BORDER
s3.shapes.add_picture("diagrams/1_top_level.png", Inches(1.15), Inches(1.38), width=Inches(10.9))

add_card(s3, 0.55, 5.65, 5.95, 1.3, "Peran Raspberry Pi 5 / PC (Host)", [
    "Training offline (DIV2K & GoPro) & kuantisasi bobot ke INT8.",
    "Mengirim stream piksel 64×64, mengatur mode_sel (0/1), & menampilkan hasil.",
], accent=C_MUTED, title_size=12.5, body_size=10.8)

add_card(s3, 6.8, 5.65, 5.98, 1.3, "Peran ZERO7 FPGA (Spartan-7 XC7S25)", [
    "Menjalankan seluruh komputasi inference CNN (Conv 1 → Conv 2 → Conv 3).",
    "Mengelola Line Buffer 3×3, Dual-Mode Weight BRAM, MAC, ReLU, & Tiling.",
], accent=C_ACCENT, title_size=12.5, body_size=10.8)

# ==============================================================================
# SLIDE 4: SPESIFIKASI MODEL CNN & FORMAT DATA
# ==============================================================================
s4 = prs.slides.add_slide(blank_layout)
add_header(s4, "Spesifikasi Model CNN & Format Data Fixed-Point", "Standarisasi bit-exact antara Golden Model Python dan implementasi RTL Verilog", 4)

add_table(s4, 0.55, 1.35, 7.6, 5.45,
          ["Parameter", "Spesifikasi Teknis"],
          [
              ["Target Hardware", "ZERO7 FPGA — AMD Spartan-7 XC7S25CSGA225-1"],
              ["Resolusi Input / Output", "64×64 Grayscale (skala eksperimen ke 128×128 via tiling)"],
              ["Topologi 3-Layer CNN", "Conv 1 (1→8), Conv 2 (8→8), Conv 3 (8→1) — Kernel 3×3, Stride 1, Pad 1"],
              ["Fungsi Aktivasi", "ReLU pada hidden layer (Conv 1 & 2); Linear + Saturasi pada Conv 3"],
              ["Format Input / Bobot / FM", "Signed INT8 (8-bit two's complement, rentang -128 s.d. 127)"],
              ["Format Bias & Akumulator", "Signed INT32 (32-bit bertanda — bebas overflow lintas channel)"],
              ["Re-Quantization & Clamping", "Arithmetic Right Shift (>>> 7 / ÷128), saturasi [0..127] atau [-128..127]"],
              ["Mode Operasi (Dual-Mode)", "mode_sel = 0: Image Denoising  |  mode_sel = 1: Image Deblurring"],
              ["Dataset Training (Offline)", "DIV2K + Gaussian noise (Denoising) & GoPro blur-sharp (Deblurring)"],
          ],
          col_widths=[2.6, 5.0], font_size=10.8)

add_card(s4, 8.45, 1.35, 4.33, 2.55, "Estimasi Beban Komputasi", [
    ("MAC per Piksel:", "9 × (1×8 + 8×8 + 8×1) = 720 MAC/piksel."),
    ("Total per Gambar (64×64):", "720 × 4.096 = 2.949.120 (~2,95 juta MAC)."),
    ("Ruang Eksplorasi VLSI:", "XC7S25 punya 80 DSP → dapat dieksplorasi 1, 4, 8, hingga 16 PE paralel."),
], accent=C_ACCENT)

add_card(s4, 8.45, 4.15, 4.33, 2.65, "Keunggulan Ukuran Bobot (~1,5 KB)", [
    ("Conv 1:", "1×8×9 = 72 bobot + 8 bias."),
    ("Conv 2:", "8×8×9 = 576 bobot + 8 bias."),
    ("Conv 3:", "8×1×9 = 72 bobot + 1 bias."),
    ("Total 2 Model:", "~1,5 KB → muat di 1 blok BRAM18K (2 KB)! Switching cukup 1 clock via mode_sel."),
], accent=C_GREEN)

# ==============================================================================
# SLIDE 5: BUILDING BLOCKS (1/3) — COMPUTE ENGINE
# ==============================================================================
s5 = prs.slides.add_slide(blank_layout)
add_header(s5, "Building Blocks (1/3): Compute Engine", "Arsitektur modular Shared Conv PE (mac_3x3.v + relu_sat.v + conv_pe.v)", 5)

d5 = s5.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(1.28), Inches(12.23), Inches(3.65))
d5.adjustments[0] = 0.03; d5.fill.solid(); d5.fill.fore_color.rgb = C_WHITE; d5.line.color.rgb = C_BORDER
s5.shapes.add_picture("diagrams/2_conv_pe.png", Inches(1.25), Inches(1.36), width=Inches(10.8))

add_card(s5, 0.55, 5.1, 3.9, 1.85, "1. MAC 3×3 (mac_3x3.v)", [
    "9 pengali signed 8b×8b → 16b (DSP48E1).",
    "Adder tree 32-bit + bias (bebas overflow).",
    "Menghitung y = bias + Σ(p_i · w_i).",
], accent=C_RED, title_size=12.5, body_size=10.5)

add_card(s5, 4.72, 5.1, 3.9, 1.85, "2. ReLU & Saturasi (relu_sat.v)", [
    "Pergeseran aritmetika kanan (>>> 7).",
    "Komparator nol ReLU: jauh lebih hemat LUT dibanding Sigmoid LUT.",
    "Saturasi mencegah wrap-around tanda.",
], accent=C_AMBER, title_size=12.5, body_size=10.5)

add_card(s5, 8.88, 5.1, 3.9, 1.85, "3. Shared Conv PE (conv_pe.v)", [
    "Wrapper gabungan MAC + ReLU dengan output register (latensi 1 clock).",
    "Dipakai bergantian oleh Layer 1, 2, & 3.",
    "Mudah direplikasi untuk multi-PE.",
], accent=C_GREEN, title_size=12.5, body_size=10.5)

# ==============================================================================
# SLIDE 6: BUILDING BLOCKS (2/3) — MEMORY & BUFFERING
# ==============================================================================
s6 = prs.slides.add_slide(blank_layout)
add_header(s6, "Building Blocks (2/3): Memory & Buffering", "Aliran piksel streaming via Line Buffer 3×3 dan Runtime Weight Switching 1-Clock", 6)

d6 = s6.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(1.28), Inches(12.23), Inches(3.75))
d6.adjustments[0] = 0.03; d6.fill.solid(); d6.fill.fore_color.rgb = C_WHITE; d6.line.color.rgb = C_BORDER
s6.shapes.add_picture("diagrams/3_memory_blocks.png", Inches(1.15), Inches(1.35), width=Inches(11.0))

add_card(s6, 0.55, 5.18, 3.9, 1.78, "4. Line Buffer 3×3", [
    "2 FIFO baris (panjang IMG_W) + 3×3 shift reg.",
    "Ubah stream 1 piksel/clk → 9 piksel paralel.",
    "window_valid aktif saat row≥2 & col≥2.",
], accent=C_ACCENT, title_size=12.5, body_size=10.5)

add_card(s6, 4.72, 5.18, 3.9, 1.78, "5. Dual-Mode Weight BRAM", [
    "Simpan bobot INT8 & bias INT32 untuk Mode 0 (Denoise) & Mode 1 (Deblur).",
    "MUX 2-to-1 via mode_sel (1 clock switch).",
    "Inisialisasi langsung dari file .hex.",
], accent=RGBColor(124, 58, 237), title_size=12.5, body_size=10.5)

add_card(s6, 8.88, 5.18, 3.9, 1.78, "6. Tiled Feature-Map BRAM", [
    "Atribut (* ram_style = \"block\" *) untuk pemetaan BRAM Vivado.",
    "Skema Ping-Pong & Tiling menekan BRAM tetap di bawah 202,5 KB.",
], accent=C_TEAL, title_size=12.5, body_size=10.5)

# ==============================================================================
# SLIDE 7: BUILDING BLOCKS (3/3) — TOP-LEVEL FSM CONTROLLER
# ==============================================================================
s7 = prs.slides.add_slide(blank_layout)
add_header(s7, "Building Blocks (3/3): Top-Level FSM Controller", "Sinkronisasi pemuatan bobot, streaming piksel, komputasi PE, dan penulisan BRAM (cnn_top.v)", 7)

d7 = s7.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(1.28), Inches(12.23), Inches(2.95))
d7.adjustments[0] = 0.03; d7.fill.solid(); d7.fill.fore_color.rgb = C_WHITE; d7.line.color.rgb = C_BORDER
s7.shapes.add_picture("diagrams/4_fsm.png", Inches(1.4), Inches(1.34), width=Inches(10.5))

add_table(s7, 0.55, 4.42, 12.23, 2.5,
          ["State FSM", "Kondisi Transisi", "Aksi Utama pada Datapath & Sinyal Kontrol"],
          [
              ["S_IDLE", "start == 1 → S_LOAD_W", "Reset wr_addr, latch mode_sel & filter_sel, set busy = 0 dan done = 0."],
              ["S_LOAD_W", "load_cnt == 9 → S_RUN", "Baca 9 bobot (w_reg[0..8]) dan 1 bias (b_reg) dari weight_rom_dual (latensi 1 clock/read)."],
              ["S_RUN", "wr_addr == TOTAL_OUT-1 → S_DONE", "Aktifkan line_buffer_3x3 → conv_pe → tulis output valid (pe_out) ke feature_map_bram."],
              ["S_DONE", "1 clock → S_IDLE", "Aktifkan pulsa done = 1 selama 1 clock (hasil siap dibaca Host), lalu kembali ke IDLE."],
          ],
          col_widths=[1.8, 3.3, 7.13], font_size=10.5)

# ==============================================================================
# SLIDE 8: CUPLIKAN KODE KUNCI RTL VERILOG
# ==============================================================================
s8 = prs.slides.add_slide(blank_layout)
add_header(s8, "Implementasi RTL: Cuplikan Kode Kunci Verilog", "Kode sintetisabel (Verilog-2005) untuk datapath MAC+ReLU dan Dual-Mode Weight ROM", 8)

def add_code_card(slide, x, y, w, h, header_txt, code_txt, accent=C_ACCENT):
    hdr = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.38))
    hdr.fill.solid(); hdr.fill.fore_color.rgb = accent; hdr.line.fill.background()
    hp = hdr.text_frame.paragraphs[0]
    hp.text = "  " + header_txt
    hp.font.name = "Calibri"; hp.font.size = Pt(11.5); hp.font.bold = True; hp.font.color.rgb = C_WHITE

    box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + 0.38), Inches(w), Inches(h - 0.38))
    box.fill.solid(); box.fill.fore_color.rgb = C_CODEBG; box.line.color.rgb = RGBColor(51, 65, 85)
    tb = slide.shapes.add_textbox(Inches(x + 0.14), Inches(y + 0.46), Inches(w - 0.28), Inches(h - 0.54))
    tf = tb.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = code_txt
    p.font.name = "Consolas"; p.font.size = Pt(9.3); p.font.color.rgb = C_CODETX

code1 = """// mac_3x3.v — 9x Signed Mult + 32-bit Adder Tree
wire signed [15:0] m0 = p0 * w0; // ... s.d. m8 = p8 * w8
assign acc_out = bias + m0 + m1 + m2 + m3
                      + m4 + m5 + m6 + m7 + m8;

// relu_sat.v — Re-quantization (>>> 7) & Clamping
wire signed [31:0] scaled = acc_in >>> SHIFT;
always @(*) begin
    if (apply_relu) begin
        if (scaled < 0)        data_out = 8'sd0;
        else if (scaled > 127) data_out = 8'sd127;
        else                   data_out = scaled[7:0];
    end else begin
        if (scaled < -128)     data_out = -8'sd128;
        else if (scaled > 127) data_out = 8'sd127;
        else                   data_out = scaled[7:0];
    end
end"""

code2 = """// weight_rom_dual.v — Runtime Switching 1-Clock
always @(posedge clk) begin
    if (mode_sel == 1'b0) begin // Mode 0: Denoising
        weight_out <= rom_w_mode0[w_addr];
        bias_out   <= rom_b_mode0[b_addr];
    end else begin              // Mode 1: Deblurring
        weight_out <= rom_w_mode1[w_addr];
        bias_out   <= rom_b_mode1[b_addr];
    end
end

// feature_map_bram.v — Force BRAM Inference
(* ram_style = "block" *) reg signed [7:0] mem [0:DEPTH-1];
always @(posedge clk) begin
    if (wr_en) mem[wr_addr] <= wr_data;
    rd_data <= mem[rd_addr];
end"""

add_code_card(s8, 0.55, 1.35, 6.0, 5.5, "Datapath Compute: mac_3x3.v & relu_sat.v", code1, accent=C_RED)
add_code_card(s8, 6.78, 1.35, 6.0, 5.5, "Datapath Memory: weight_rom_dual.v & feature_map_bram.v", code2, accent=C_BLUE)

# ==============================================================================
# SLIDE 9: METODOLOGI VERIFIKASI BIT-EXACT
# ==============================================================================
s9 = prs.slides.add_slide(blank_layout)
add_header(s9, "Metodologi Verifikasi Bit-Exact", "Alur otomatis dari Golden Model Python ke Self-Checking Testbench di Icarus Verilog", 9)

# Pipeline flow boxes
flow_steps = [
    ("1. Golden Model", "golden_model.py\n(NumPy INT8/INT32)", C_BLUE),
    ("2. Export Vectors", "test_vectors/*.hex\n(Two's Complement)", C_TEAL),
    ("3. RTL Simulation", "Icarus Verilog\n(iverilog + vvp)", C_AMBER),
    ("4. Auto-Check", "Self-Checking TB\nPASS/FAIL + .vcd", C_GREEN),
]
for idx, (ftitle, fsub, fcol) in enumerate(flow_steps):
    bx = 0.55 + idx * 3.15
    box = s9.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(bx), Inches(1.45), Inches(2.75), Inches(1.15))
    box.adjustments[0] = 0.08; box.fill.solid(); box.fill.fore_color.rgb = fcol; box.line.fill.background()
    tf = box.text_frame; tf.word_wrap = True
    p1 = tf.paragraphs[0]; p1.text = ftitle; p1.alignment = PP_ALIGN.CENTER
    p1.font.name = "Calibri"; p1.font.size = Pt(13); p1.font.bold = True; p1.font.color.rgb = C_WHITE
    p2 = tf.add_paragraph(); p2.text = fsub; p2.alignment = PP_ALIGN.CENTER
    p2.font.name = "Calibri"; p2.font.size = Pt(10.5); p2.font.color.rgb = C_WHITE
    if idx < 3:
        arr = s9.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(bx + 2.8), Inches(1.88), Inches(0.3), Inches(0.28))
        arr.fill.solid(); arr.fill.fore_color.rgb = C_MUTED; arr.line.fill.background()

add_card(s9, 0.55, 2.95, 3.9, 3.9, "Unit Test 1: tb_conv_pe.v", [
    ("Target:", "mac_3x3.v + relu_sat.v + conv_pe.v"),
    ("Skenario:", "10 vektor acak (9 piksel INT8 × 9 bobot INT8 + bias INT32)."),
    ("Kriteria Lulus:", "Output pe_out harus 100% bit-exact dengan unit_mac_expected.hex (selisih = 0)."),
], accent=C_RED)

add_card(s9, 4.72, 2.95, 3.9, 3.9, "Unit Test 2: tb_memory_blocks.v", [
    ("Target:", "weight_rom_dual.v & line_buffer_3x3.v"),
    ("Skenario ROM:", "144 akses baca (72 bobot + bias pada Mode 0 & Mode 1)."),
    ("Skenario Line Buffer:", "Streaming citra 8×8 (64 piksel) → verifikasi 36/36 jendela 3×3 valid."),
], accent=RGBColor(124, 58, 237))

add_card(s9, 8.88, 2.95, 3.9, 3.9, "Integration Test: tb_cnn_top.v", [
    ("Target:", "Seluruh sistem cnn_top.v + feature_map_bram.v"),
    ("Skenario Dual-Mode:", "Jalankan Mode 0 (Denoising) lalu langsung ganti Mode 1 (Deblurring) tanpa reset/re-synthesis."),
    ("Kriteria Lulus:", "Sinyal done aktif tepat waktu & hasil tersimpan di BRAM."),
], accent=C_GREEN)

# ==============================================================================
# SLIDE 10: TEMPLATE HASIL SIMULASI RTL & WAVEFORM
# ==============================================================================
s10 = prs.slides.add_slide(blank_layout)
add_header(s10, "Hasil Simulasi RTL & Waveform [Template Siap Isi]", "Bukti verifikasi fungsional komponen dan top-level di Icarus Verilog + GTKWave", 10)

add_table(s10, 0.55, 1.32, 12.23, 2.15,
          ["Modul / Testbench", "Jumlah Kasus Uji", "Status", "Catatan / Latensi"],
          [
              ["conv_pe.v (tb_conv_pe.v)", "10 vektor acak", "[ISI: PASS]", "10/10 bit-exact (latensi 1 clock)"],
              ["weight_rom_dual.v (tb_memory_blocks.v)", "144 akses (Mode 0 & 1)", "[ISI: PASS]", "Runtime switching 1 clock via mode_sel"],
              ["line_buffer_3x3.v (tb_memory_blocks.v)", "36 jendela valid (8×8)", "[ISI: PASS]", "36/36 jendela 3×3 cocok 100%"],
              ["cnn_top.v (tb_cnn_top.v)", "Mode 0 + Mode 1", "[ISI: PASS]", "Total clock: [ISI ANGKA] cycles"],
          ],
          col_widths=[3.6, 2.4, 1.7, 4.53], font_size=10.5)

# Drop zones for screenshots
for dx, dtitle, dsub in [
    (0.55, "[TEMPEL SCREENSHOT 1: OUTPUT TERMINAL vvp]", "Tampilkan log PASS dari tb_conv_pe, tb_memory_blocks, dan tb_cnn_top"),
    (6.8,  "[TEMPEL SCREENSHOT 2: WAVEFORM GTKWAVE]", "Sorot sinyal: clk, mode_sel, window_valid, pe_out, dan done (tb_cnn_top.vcd)"),
]:
    dz = s10.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(dx), Inches(3.72), Inches(5.98), Inches(3.2))
    dz.adjustments[0] = 0.04; dz.fill.solid(); dz.fill.fore_color.rgb = RGBColor(241, 245, 249)
    dz.line.color.rgb = C_ACCENT; dz.line.width = Pt(1.5)
    tf = dz.text_frame; tf.word_wrap = True
    p1 = tf.paragraphs[0]; p1.text = dtitle; p1.alignment = PP_ALIGN.CENTER
    p1.font.name = "Calibri"; p1.font.size = Pt(12); p1.font.bold = True; p1.font.color.rgb = C_BLUE
    p2 = tf.add_paragraph(); p2.text = "\n" + dsub; p2.alignment = PP_ALIGN.CENTER
    p2.font.name = "Calibri"; p2.font.size = Pt(10.5); p2.font.color.rgb = C_MUTED

# ==============================================================================
# SLIDE 11: TEMPLATE ESTIMASI SYNTHESIS FPGA (VIVADO)
# ==============================================================================
s11 = prs.slides.add_slide(blank_layout)
add_header(s11, "Estimasi Awal Synthesis FPGA — Vivado XC7S25 [Template]", "Target: xc7s25csga225-1  |  IMG_W=64, IMG_H=64  |  Target Clock: 100 MHz (10 ns)", 11)

add_table(s11, 0.55, 1.35, 6.75, 4.15,
          ["Resource / Metrik", "Terpakai", "Kapasitas XC7S25", "Utilisasi"],
          [
              ["Slice LUTs", "[ISI]", "14.600", "[ISI]%"],
              ["Slice Registers (FF)", "[ISI]", "29.200", "[ISI]%"],
              ["Block RAM Tile (BRAM)", "[ISI]", "45 (1.620 Kb)", "[ISI]%"],
              ["DSP48E1 Slices", "[ISI]", "80", "[ISI]%"],
              ["WNS (Worst Negative Slack)", "[ISI] ns", "≥ 0 ns", "—"],
              ["Estimasi Fmax", "[ISI] MHz", "—", "1000 / (10 - WNS)"],
          ],
          col_widths=[2.45, 1.3, 1.7, 1.3], font_size=10.5)

add_card(s11, 0.55, 5.72, 6.75, 1.2, "Perintah Cepat Tcl Vivado (1 Klik)", [
    "synth_design -top cnn_top -part xc7s25csga225-1 -generic IMG_W=64 -generic IMG_H=64",
    "report_utilization -file utilization_xc7s25.txt  |  report_timing_summary -file timing_xc7s25.txt",
], accent=C_TEAL, title_size=11.5, body_size=9.5)

dz_v = s11.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.55), Inches(1.35), Inches(5.23), Inches(5.57))
dz_v.adjustments[0] = 0.04; dz_v.fill.solid(); dz_v.fill.fore_color.rgb = RGBColor(241, 245, 249)
dz_v.line.color.rgb = C_BLUE; dz_v.line.width = Pt(1.5)
tfv = dz_v.text_frame; tfv.word_wrap = True
pv1 = tfv.paragraphs[0]; pv1.text = "[TEMPEL SCREENSHOT VIVADO]"; pv1.alignment = PP_ALIGN.CENTER
pv1.font.name = "Calibri"; pv1.font.size = Pt(13); pv1.font.bold = True; pv1.font.color.rgb = C_BLUE
pv2 = tfv.add_paragraph(); pv2.text = "\nTempel gambar Utilization Report\n& Timing Summary (WNS / Fmax)\ndari Vivado untuk target\nxc7s25csga225-1"; pv2.alignment = PP_ALIGN.CENTER
pv2.font.name = "Calibri"; pv2.font.size = Pt(11); pv2.font.color.rgb = C_MUTED

# ==============================================================================
# SLIDE 12: STATUS PROGRES & ROADMAP
# ==============================================================================
s12 = prs.slides.add_slide(blank_layout)
add_header(s12, "Status Progres Tim & Roadmap Kerja", "Progres per 1 Desember 2026 menuju Laporan Akhir LSI Design Contest (31 Januari 2027)", 12)

add_table(s12, 0.55, 1.35, 12.23, 3.15,
          ["Tahapan Kerja", "PIC", "Status (1 Des 2026)", "Target Lanjutan"],
          [
              ["Arsitektur, Golden Model INT8 & Test Vector", "Orang 1", "Selesai", "Training DIV2K & GoPro + evaluasi PSNR/SSIM (Float vs INT8)"],
              ["RTL Compute (mac_3x3, relu_sat, conv_pe + TB)", "Orang 2", "Selesai & PASS", "Eksplorasi Multi-PE (4/8/16 MAC paralel) pada 80 DSP"],
              ["RTL Memory (line_buffer_3x3, weight_rom + TB)", "Orang 3", "Selesai & PASS", "Implementasi Tiling & Ping-Pong BRAM (resolusi 64×64 & 128×128)"],
              ["Integrasi Top-Level (cnn_top) & Synthesis XC7S25", "Tim", "In Progress", "Full 3-Layer inference & perbandingan Baseline vs Proposed"],
              ["Deploy Board ZERO7 + RPi 5 & Paper Final", "Tim", "Rencana", "Pengukuran end-to-end, Laporan Akhir & Synthesis Report (31 Jan 2027)"],
          ],
          col_widths=[3.7, 1.15, 1.85, 5.53], font_size=10.3)

# Roadmap visual strip
rm_title = s12.shapes.add_textbox(Inches(0.55), Inches(4.7), Inches(12.0), Inches(0.35))
rmp = rm_title.text_frame.paragraphs[0]
rmp.text = "ROADMAP MENUJU LSI DESIGN CONTEST 2027"
rmp.font.name = "Calibri"; rmp.font.size = Pt(12); rmp.font.bold = True; rmp.font.color.rgb = C_NAVY

phases = [
    ("Fase 1 (29 Nov–6 Des)", "Feasibility & RTL Inti\nTraining DIV2K/GoPro,\nKuantisasi INT8", C_ACCENT),
    ("Fase 2 (7–20 Des)", "Full 3-Layer RTL\nMulti-PE, Tiling BRAM,\nVerifikasi Bit-Exact", C_TEAL),
    ("Fase 3 (21 Des–17 Jan)", "FPGA ZERO7 & RPi 5\nBaseline vs Proposed,\nUkur Latency & FPS", C_AMBER),
    ("Fase 4 (18–31 Jan)", "Finalisasi & Submit\nLaporan Akhir + Synth\n(Presentasi 5 Mar 2027)", C_GREEN),
]
for idx, (ptit, pdesc, pcol) in enumerate(phases):
    px = 0.55 + idx * 3.12
    pcard = s12.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(px), Inches(5.12), Inches(2.88), Inches(1.75))
    pcard.adjustments[0] = 0.06; pcard.fill.solid(); pcard.fill.fore_color.rgb = C_WHITE; pcard.line.color.rgb = pcol; pcard.line.width = Pt(1.8)
    phdr = s12.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(px), Inches(5.12), Inches(2.88), Inches(0.38))
    phdr.fill.solid(); phdr.fill.fore_color.rgb = pcol; phdr.line.fill.background()
    php = phdr.text_frame.paragraphs[0]; php.text = ptit; php.alignment = PP_ALIGN.CENTER
    php.font.name = "Calibri"; php.font.size = Pt(10.5); php.font.bold = True; php.font.color.rgb = C_WHITE
    ptb = s12.shapes.add_textbox(Inches(px + 0.12), Inches(5.58), Inches(2.64), Inches(1.2))
    ptf = ptb.text_frame; ptf.word_wrap = True
    pp = ptf.paragraphs[0]; pp.text = pdesc; pp.alignment = PP_ALIGN.CENTER
    pp.font.name = "Calibri"; pp.font.size = Pt(10.3); pp.font.color.rgb = C_TEXT

out_path = "Presentasi_BRAM_Aware_CNN_Accelerator_XC7S25.pptx"
prs.save(out_path)
print("PPTX berhasil dibuat:", out_path)