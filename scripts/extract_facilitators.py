"""Extract Base facilitator addresses from x402scan's facilitator definitions.

Input: data/raw/facilitators/*.ts (fetched at the commit in data/raw/x402scan_commit.txt)
Output: data/facilitators_base.json  -> {address_lowercase: facilitator_id}
"""
import json
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
out = {}
for f in sorted((root / "data/raw/facilitators").glob("*.ts")):
    text = f.read_text()
    m = re.search(r"\bid:\s*'([^']+)'", text)
    if not m:
        continue
    fid = m.group(1)
    network = None
    for line in text.splitlines():
        n = re.search(r"\[Network\.(\w+)\]", line)
        if n:
            network = n.group(1)
        a = re.search(r"address:\s*'(0x[0-9a-fA-F]{40})'", line)
        if a and network == "BASE":
            out[a.group(1).lower()] = fid
(root / "data/facilitators_base.json").write_text(json.dumps(out, indent=1, sort_keys=True))
ids = sorted(set(out.values()))
print(len(out), "addresses,", len(ids), "facilitators:", ", ".join(ids))
