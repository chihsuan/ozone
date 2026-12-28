#!/usr/bin/env python3
# Licensed to the Apache Software Foundation (ASF) under one or more
# contributor license agreements.  See the NOTICE file distributed with
# this work for additional information regarding copyright ownership.
# The ASF licenses this file to You under the Apache License, Version 2.0
# (the "License"); you may not use this file except in compliance with
# the License.  You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Fork-only experiment: can per-module CycloneDX boms identify every packaged jar by SHA-256?
# Usage: exp_bom_lookup.py <workspace> <distribution> <pr-index.json> <m2-only-index-rc>

import collections
import hashlib
import json
import sys
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    workspace, distribution, index_path, m2_rc = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
    lookup = collections.defaultdict(set)
    boms = sorted(p for p in workspace.rglob("target/bom.json") if "/.git/" not in str(p))
    for bom in boms:
        data = json.loads(bom.read_text())
        components = list(data.get("components", []))
        if "component" in data.get("metadata", {}):
            components.append(data["metadata"]["component"])
        for c in components:
            for h in c.get("hashes", []):
                if h.get("alg") == "SHA-256":
                    lookup[h["content"]].add(f"{c.get('group')}:{c.get('name')}")
    pr_index = json.loads(index_path.read_text())["jars"]

    result = collections.defaultdict(list)
    for jar in sorted((distribution / "share/ozone/lib").rglob("*.jar")):
        rel = jar.relative_to(distribution).as_posix()
        expected = pr_index[rel]["coordinate"]
        kind = "ozone" if expected.startswith("org.apache.ozone:") else "third-party"
        found = lookup.get(sha256(jar), set())
        if not found:
            result[f"{kind} miss"].append(rel)
        elif len(found) > 1:
            result[f"{kind} ambiguous"].append(f"{rel} {sorted(found)}")
        elif next(iter(found)) != expected:
            result[f"{kind} disagree"].append(f"{rel} bom={next(iter(found))} pr={expected}")
        else:
            result[f"{kind} ok"].append(rel)

    lines = [f"boms scanned: {len(boms)}"]
    for key in sorted(result):
        lines.append(f"{key}: {len(result[key])}")
        if not key.endswith(" ok"):
            lines.extend(f"  {item}" for item in result[key])
    lines.append(f"PR index without --reactor-root (m2 only) exit code: {m2_rc}")
    third_party_ok = not any(k.startswith("third-party") and not k.endswith(" ok") for k in result)
    ozone_ok = not any(k.startswith("ozone") and not k.endswith(" ok") for k in result)
    lines.append(f"RESULT third-party via bom: {'PASS' if third_party_ok else 'FAIL'}")
    lines.append(f"RESULT ozone via bom: {'PASS' if ozone_ok else 'FAIL'}")
    lines.append(f"RESULT m2 only (no reactor scan): {'PASS' if m2_rc == '0' else 'FAIL'}")
    print("\n".join(lines))
    return 0 if third_party_ok and ozone_ok and m2_rc == "0" else 1


if __name__ == "__main__":
    sys.exit(main())
