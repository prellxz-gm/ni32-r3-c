#!/usr/bin/env python3
"""ni32-r3-c entrypoint — Cinematic Magazine Mosaic, Saturday 5 December 2026.

Stdlib-only runtime: copies the pre-built entry.png (bundled next to this
file) into the grader output directory. No network, no image processing,
no directory removal — the output directory is created if missing.

Output directory: $MAKEFUN_OUTPUT_DIR, falling back to /output.
"""

import hashlib
import os
import shutil
import struct
import sys

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 1 * 1024 * 1024  # 1 MiB
EXPECTED_SIZE = (1024, 1024)


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "entry.png")
    if not os.path.isfile(src):
        fail("entry.png not found next to main.py: " + src)

    with open(src, "rb") as f:
        head = f.read(8)
        if head != PNG_MAGIC:
            fail("entry.png is not a PNG file")
        ihdr = f.read(25)
        if len(ihdr) < 25 or ihdr[4:8] != b"IHDR":
            fail("entry.png has no IHDR chunk")
        width, height = struct.unpack(">II", ihdr[8:16])
        if (width, height) != EXPECTED_SIZE:
            fail("entry.png is %dx%d, expected 1024x1024" % (width, height))
    size = os.path.getsize(src)
    if size > MAX_BYTES:
        fail("entry.png is %d bytes, over the 1 MiB limit" % size)

    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)  # mkdir-only, never removes anything
    dst = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, dst)

    with open(dst, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    print("wrote %s (%d bytes, sha256 %s)" % (dst, size, digest))


if __name__ == "__main__":
    main()
