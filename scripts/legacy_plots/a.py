import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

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
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.92))

# --- FIX DIAGRAM 1: TOP-LEVEL ARCHITECTURE (CLEAN NON-OVERLAPPING ROUTING) ---
fig, ax = plt.subplots(figsize=(10.5, 4.7), dpi=220)
ax.set_xlim(0, 12.6)
ax.set_ylim(-0.15, 5.75)
ax.axis("off")

host_bg = FancyBboxPatch((0.2, 0.35), 2.7, 5.15, boxstyle="round,pad=0.05,rounding_size=0.18",
                         facecolor="#F1F5F9", edgecolor="#64748B", linewidth=1.6, zorder=1)
ax.add_patch(host_bg)
ax.text(1.55, 5.25, "Raspberry Pi 5 / PC (Host)", ha="center", va="center", fontsize=10, fontweight="bold", color="#1E293B")

fpga_bg = FancyBboxPatch((3.6, 0.35), 8.8, 5.15, boxstyle="round,pad=0.05,rounding_size=0.18",
                         facecolor="#F8FAFC", edgecolor="#1E3A8A", linewidth=2.0, zorder=1)
ax.add_patch(fpga_bg)
ax.text(8.0, 5.25, "ZERO7 FPGA (Spartan-7 XC7S25) — BRAM-Aware CNN Accelerator", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#1E3A8A")

# Host boxes
draw_box(ax, 0.45, 3.6, 2.2, 0.85, "Input Image\n(64×64 Grayscale INT8)", fc="#DBEAFE", ec="#2563EB")
draw_box(ax, 0.45, 2.15, 2.2, 0.85, "Mode Select\n(0: Denoise | 1: Deblur)", fc="#FEF3C7", ec="#D97706")
draw_box(ax, 0.45, 0.65, 2.2, 0.85, "Restored Output\n(64×64 Grayscale INT8)", fc="#DCFCE7", ec="#16A34A")

# FPGA boxes
draw_box(ax, 4.0, 3.6, 2.2, 0.85, "Line Buffer 3×3\n(Streaming Window)", fc="#DBEAFE", ec="#2563EB")
draw_box(ax, 4.0, 2.15, 2.2, 0.85, "Dual-Mode Weight\n& Bias BRAM (~1.5 KB)", fc="#F3E8FF", ec="#7C3AED")
draw_box(ax, 4.0, 0.65, 2.2, 0.85, "Top-Level FSM\nController", fc="#FEF3C7", ec="#D97706")

draw_box(ax, 7.2, 2.8, 2.3, 1.05, "Shared Conv PE\n(MAC 3×3 + ReLU & Sat)\nINT8 × INT8 → INT32", fc="#FEE2E2", ec="#DC2626")
draw_box(ax, 9.95, 0.65, 2.15, 0.95, "Tiled Feature-Map\nBRAM Buffer\n(Ping-Pong)", fc="#DCFCE7", ec="#16A34A")

# Dataflow arrows
draw_arrow(ax, 2.65, 4.02, 4.0, 4.02, "Stream 8-bit", color="#1D4ED8", ly=4.28)
draw_arrow(ax, 2.65, 2.57, 4.0, 1.07, "mode_sel", color="#B45309", rad=0.12, lx=3.25, ly=1.62)
draw_arrow(ax, 6.2, 4.02, 7.2, 3.55, "9 Piksel", color="#1D4ED8", lx=6.68, ly=4.02)
draw_arrow(ax, 6.2, 2.57, 7.2, 3.1, "9 Bobot+Bias", color="#6D28D9", lx=6.68, ly=2.55)
draw_arrow(ax, 9.5, 3.25, 10.65, 1.6, "Feature Map\nINT8", color="#15803D", rad=-0.18, lx=10.55, ly=2.72)

# Clean TOP feedback loop (Iterasi Layer 2 & 3)
ax.plot([11.55, 11.55, 5.1, 5.1], [1.6, 4.78, 4.78, 4.45], color="#0D9488", lw=1.8, zorder=2)
draw_arrow(ax, 5.1, 4.65, 5.1, 4.45, "", color="#0D9488", lw=1.8)
ax.text(8.35, 4.78, "Iterasi Layer 2 & 3 (Data Reuse ke Line Buffer)", ha="center", va="center", fontsize=8.2, fontweight="bold", color="#0F766E",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#0D9488", lw=0.9), zorder=6)

# Clean BOTTOM output return to Host
ax.plot([11.02, 11.02, 1.55, 1.55], [0.65, 0.05, 0.05, 0.65], color="#15803D", lw=1.8, zorder=2)
draw_arrow(ax, 1.55, 0.45, 1.55, 0.65, "", color="#15803D", lw=1.8)
ax.text(6.25, 0.05, "Restored Image Output (INT8 Stream)", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#15803D",
        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"), zorder=6)

# Control dashed arrows (cleanly routed below/between)
draw_arrow(ax, 5.1, 1.5, 5.1, 2.15, "addr, mode", color="#64748B", ls="--", lw=1.3, lx=4.42, ly=1.82)
draw_arrow(ax, 6.2, 1.07, 9.95, 1.07, "wr_en / rd_addr", color="#64748B", ls="--", lw=1.3, ly=0.86)
draw_arrow(ax, 6.2, 1.32, 8.35, 2.8, "valid, apply_relu", color="#64748B", ls="--", lw=1.3, lx=7.45, ly=1.82)

plt.tight_layout(pad=0.15)
plt.savefig("diagrams/1_top_level.png", dpi=220, transparent=True)
plt.close()

# --- FIX DIAGRAM 4: FSM CONTROLLER (CLEAN BOTTOM RETURN ARROW) ---
fig, ax = plt.subplots(figsize=(10.5, 3.2), dpi=220)
ax.set_xlim(0, 12.0)
ax.set_ylim(0, 3.6)
ax.axis("off")

states = [
    (1.2, 1.9, "S_IDLE\nTunggu start\nLatch mode", "#F1F5F9", "#475569"),
    (4.3, 1.9, "S_LOAD_W\nMuat 9 bobot\n+ 1 bias (9 clk)", "#DBEAFE", "#2563EB"),
    (7.5, 1.9, "S_RUN\nStream LineBuf\n→ Conv PE → BRAM", "#FEE2E2", "#DC2626"),
    (10.6, 1.9, "S_DONE\ndone = 1\n(1 clock)", "#DCFCE7", "#16A34A"),
]
for cx, cy, txt, fc, ec in states:
    ell = patches.Ellipse((cx, cy), 2.15, 1.4, facecolor=fc, edgecolor=ec, linewidth=2.0, zorder=3)
    ax.add_patch(ell)
    ax.text(cx, cy, txt, ha="center", va="center", fontsize=8.6, fontweight="bold", color="#0F172A", zorder=4)

draw_arrow(ax, 1.2, 3.35, 1.2, 2.62, "rst_n == 0", color="#DC2626", ls="--", lx=1.95, ly=3.1)
draw_arrow(ax, 2.28, 1.9, 3.22, 1.9, "start == 1", color="#1E293B", ly=2.24)
draw_arrow(ax, 5.38, 1.9, 6.42, 1.9, "load_cnt == 9", color="#1D4ED8", ly=2.24)
draw_arrow(ax, 8.58, 1.9, 9.52, 1.9, "wr_addr ==\nTOTAL_OUT-1", color="#B91C1C", ly=2.36)

# Clean orthogonal return path BELOW states (S_DONE -> S_IDLE)
ax.plot([10.6, 10.6, 1.2, 1.2], [1.2, 0.35, 0.35, 1.2], color="#15803D", lw=1.8, zorder=2)
draw_arrow(ax, 1.2, 1.0, 1.2, 1.2, "", color="#15803D", lw=1.8)
ax.text(5.9, 0.35, "Setelah 1 clock (kembali ke S_IDLE)", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#15803D",
        bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#16A34A", lw=0.8), zorder=6)

# Self loop S_RUN
draw_arrow(ax, 7.1, 2.6, 7.9, 2.6, "pe_valid & belum selesai", color="#DC2626", rad=-0.65, lx=7.5, ly=3.32)

plt.tight_layout(pad=0.1)
plt.savefig("diagrams/4_fsm.png", dpi=220, transparent=True)
plt.close()

# ==============================================================================
# RE-EMBED FIXED IMAGES INTO EXISTING PPTX SLIDES 3 & 7
# ==============================================================================
prs = Presentation("Presentasi_BRAM_Aware_CNN_Accelerator_XC7S25.pptx")

# Replace picture on Slide 3 (index 2)
s3 = prs.slides[2]
for sh in list(s3.shapes):
    if sh.shape_type == 13: # PICTURE
        sp = sh._element
        sp.getparent().remove(sp)
s3.shapes.add_picture("diagrams/1_top_level.png", Inches(1.15), Inches(1.34), width=Inches(10.85))

# Replace picture on Slide 7 (index 6)
s7 = prs.slides[6]
for sh in list(s7.shapes):
    if sh.shape_type == 13: # PICTURE
        sp = sh._element
        sp.getparent().remove(sp)
s7.shapes.add_picture("diagrams/4_fsm.png", Inches(1.4), Inches(1.32), width=Inches(10.5))

out_path = "Presentasi_BRAM_Aware_CNN_Accelerator_XC7S25.pptx"
prs.save(out_path)
print("PPTX final (diagram sudah diperbaiki) berhasil disimpan:", out_path)