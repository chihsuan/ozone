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

# Fork-only experiment: can THIRD-PARTY.txt plus an Ozone-version filename rule identify every packaged jar?
# Usage: exp_thirdparty_lookup.py <THIRD-PARTY.txt> <distribution> <pr-index.json>

import json
import re
import sys
from pathlib import Path


def main():
    third_party, distribution, index_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    gavs = set(re.findall(r"\(([^\s():]+):([^\s():]+):([^\s():]+)(?: - [^)]*)?\)", third_party.read_text()))
    ozone_version = distribution.name[len("ozone-"):]
    pr_index = json.loads(index_path.read_text())["jars"]

    problems = []
    counts = {"third-party ok": 0, "ozone skipped": 0}
    for jar in sorted((distribution / "share/ozone/lib").rglob("*.jar")):
        rel = jar.relative_to(distribution).as_posix()
        expected = pr_index[rel]["coordinate"]
        is_ozone = expected.startswith("org.apache.ozone:")
        stem = jar.name[:-len(".jar")]
        if stem.endswith(f"-{ozone_version}"):
            if is_ozone:
                counts["ozone skipped"] += 1
            else:
                problems.append(f"third-party jar skipped by Ozone rule: {rel} ({expected})")
            continue
        if is_ozone:
            problems.append(f"Ozone jar not caught by Ozone rule: {rel}")
            continue
        found = {f"{g}:{a}" for g, a, v in gavs if stem == f"{a}-{v}" or stem.startswith(f"{a}-{v}-")}
        if not found:
            problems.append(f"no THIRD-PARTY.txt entry: {rel}")
        elif len(found) > 1:
            problems.append(f"ambiguous: {rel} {sorted(found)}")
        elif found != {expected}:
            problems.append(f"disagrees with PR index: {rel} third-party={found.pop()} pr={expected}")
        else:
            counts["third-party ok"] += 1

    lines = [f"THIRD-PARTY.txt GAVs: {len(gavs)}, Ozone version rule: -{ozone_version}.jar"]
    lines += [f"{key}: {value}" for key, value in counts.items()]
    lines += [f"PROBLEM {p}" for p in problems]
    lines.append(f"RESULT THIRD-PARTY.txt lookup: {'PASS' if not problems else 'FAIL'}")
    print("\n".join(lines))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
