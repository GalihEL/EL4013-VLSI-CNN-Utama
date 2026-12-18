"""Unpacks trained_bundle.zip downloaded from Google Colab into sw/trained_64x64/, sw/checkpoints/, and docs/evidence/
without overwriting legacy sw/test_vectors/."""
import os
import sys
import zipfile
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CANDIDATES = [
    os.path.join(ROOT, "sw", "trained_bundle.zip"),
    os.path.join(ROOT, "trained_bundle.zip"),
    os.path.join(os.path.expanduser("~"), "Downloads", "trained_bundle.zip"),
]

bundle_path = sys.argv[1] if len(sys.argv) > 1 else next((p for p in DEFAULT_CANDIDATES if os.path.exists(p)), None)
if not bundle_path or not os.path.exists(bundle_path):
    print("ERROR: trained_bundle.zip not found. Pass path as argument or place in sw/trained_bundle.zip")
    sys.exit(1)

print(f"Importing bundle: {bundle_path}")
with zipfile.ZipFile(bundle_path) as zf:
    for member in zf.namelist():
        if member.endswith("/"):
            continue
        if member.startswith("trained_64x64/"):
            dst = os.path.join(ROOT, "sw", member)
        elif member.startswith("checkpoints/"):
            dst = os.path.join(ROOT, "sw", member)
        elif member.startswith("evidence/"):
            dst = os.path.join(ROOT, "docs", member)
        else:
            dst = os.path.join(ROOT, "sw", "trained_64x64", member)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with zf.open(member) as src, open(dst, "wb") as out:
            shutil.copyfileobj(src, out)

print("Done! Extracted to sw/trained_64x64/, sw/checkpoints/, and docs/evidence/ (legacy sw/test_vectors/ untouched).")
