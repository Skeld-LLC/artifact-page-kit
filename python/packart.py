# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Pack art/*.webp into art-N.json side files (name -> base64), each under 2.8 million base64 characters, small
enough for Claude to read back from an artifact. Usage: python3 -I packart.py <page_root> <outdir>  (reads <page_root>/art)

Every picture is read before anything in <outdir> changes, so a run that stops leaves the last good files alone. Only
files named art-<number>.json are replaced."""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pagekit import read_pictures


def pack(art_dir, out_dir, limit=2_800_000):
    pictures = read_pictures(art_dir)
    if not pictures:
        raise ValueError("no .webp pictures in " + art_dir)
    big = ["%s (%.1f million)" % (n, len(b) / 1e6) for n, b in pictures.items() if len(b) > limit]
    if big:
        raise ValueError("too large for one side file of %.1f million characters, so make these smaller: %s" % (limit / 1e6, ", ".join(big)))
    packs, size = [{}], 0
    for name, b64 in pictures.items():
        if size + len(b64) > limit:
            packs.append({})
            size = 0
        packs[-1][name] = b64
        size += len(b64)
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if re.fullmatch(r"art-\d+\.json", f):
            os.remove(os.path.join(out_dir, f))
    for i, p in enumerate(packs, 1):
        text = json.dumps(p, separators=(",", ":"))
        with open(os.path.join(out_dir, "art-%d.json" % i), "w", encoding="utf-8") as f:
            f.write(text)
        print("art-%d.json" % i, len(p), len(text))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        pack(os.path.join(sys.argv[1], "art"), sys.argv[2])
    except (OSError, ValueError) as e:
        sys.exit("packart: %s" % e)
