"""Repack the installed, already compiled insightface as a wheel, so users need no C++ compiler.

make_wheel.py <output folder>   run with the environment the app was built in
"""
import base64
import hashlib
import sys
import zipfile
from importlib.metadata import distribution
from pathlib import Path

SKIP = {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json"}

out = Path(sys.argv[1])
dist = distribution("insightface")
info = next(f.parts[0] for f in dist.files if f.parts[0].endswith(".dist-info"))
tag = next(line.split(": ")[1] for line in dist.read_text("WHEEL").splitlines() if line.startswith("Tag: "))
out.mkdir(parents=True, exist_ok=True)
wheel = out / f"insightface-{dist.version}-{tag}.whl"
records = []
with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
    for file in dist.files:
        if ".." in file.parts or "__pycache__" in file.parts or file.name in SKIP:
            continue
        data = file.locate().read_bytes()
        archive.writestr(file.as_posix(), data)
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        records.append(f"{file.as_posix()},sha256={digest},{len(data)}")
    records.append(f"{info}/RECORD,,")
    archive.writestr(f"{info}/RECORD", "\n".join(records) + "\n")
assert any(r.split(",")[0].endswith(".pyd") for r in records), "no compiled part: this insightface is unusable"
print(wheel)
