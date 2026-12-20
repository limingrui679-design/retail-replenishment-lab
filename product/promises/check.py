"""Verify the shared Olist panel. Pass --also to compare with its original build."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PANEL = HERE.parent / "public/promises-data.js"
if (
    hashlib.sha256(PANEL.read_bytes()).hexdigest()
    != "11cfd72a47bc13eca489aab6aed2a3b3222e15b5ed678a343074360fbb34e726"
):
    raise ValueError("Unexpected delivery study")
data = json.loads(PANEL.read_text().split(" = ")[1].strip().removesuffix(";"))
for k, states in enumerate(data["guard"]):
    for first, second in zip(*states, strict=True):
        for a in (first, second):
            if not (a[2] <= a[3] and a[4] <= a[5] <= a[0]):
                raise ValueError("Bad receipt bounds")
        if 2 * (first[3] + second[3]) > k * (first[0] + second[0]):
            raise ValueError("Destination limit exceeded")
if len(sys.argv) > 1:
    if len(sys.argv) != 3 or sys.argv[1] != "--also":
        raise ValueError("Use --also PATH to Olist")
    other = Path(sys.argv[2]).resolve() / "product"
    if (other / "public/promises-data.js").read_bytes() != PANEL.read_bytes():
        raise ValueError("Different data")
    subprocess.run(
        [sys.executable, "-I", "-B", "-S", str(other / "promises/check.py")], check=True
    )
print("Shared Olist data and destination limits verified.")
