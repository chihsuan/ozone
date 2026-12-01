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

# Experiment: after triggering Recon OM DB sync, do OM tasks always catch up with OmDeltaRequest?
import json
import subprocess
import sys
import time
import urllib.request

BASE = 'http://recon:9888/api/v1'
NON_OM = {'OmDeltaRequest', 'OmSnapshotRequest', 'REPROCESS_STAGING', 'ContainerHealthTask', 'PipelineSyncTask',
          'ContainerSizeCountTask'}
# names checked by recon-taskstatus.robot today
ROBOT_NAMES = {'NSSummaryTask', 'ContainerKeyMapperTask', 'FileSizeCountTask', 'OmTableInsightTask'}
ITERATIONS = int(sys.argv[1]) if len(sys.argv) > 1 else 200
TIMEOUT = 60


def status():
    with urllib.request.urlopen(BASE + '/task/status', timeout=10) as r:
        return {t['taskName']: t for t in json.load(r)}


def trigger():
    with urllib.request.urlopen(BASE + '/triggerdbsync/om', timeout=10) as r:
        return r.read().decode().strip()


def om_tasks(st):
    return {k: v for k, v in st.items() if k not in NON_OM}


def mismatched(st, names=None):
    """Tasks the robot check would flag: not running and seq != OmDeltaRequest seq."""
    delta = st['OmDeltaRequest']['lastUpdatedSeqNumber']
    return [k for k, v in om_tasks(st).items()
            if (names is None or k in names) and v['isCurrentTaskRunning'] == 0 and v['lastUpdatedSeqNumber'] != delta]


def converged(st):
    delta = st['OmDeltaRequest']['lastUpdatedSeqNumber']
    return all(v['isCurrentTaskRunning'] == 0 and v['lastUpdatedSeqNumber'] == delta for v in om_tasks(st).values())


def summary(st):
    return ', '.join(f"{k}={v['lastUpdatedSeqNumber']}/r{v['isCurrentTaskRunning']}/s{v['lastTaskRunStatus']}"
                     for k, v in sorted(st.items()))


def wait_converged(label):
    start = time.monotonic()
    while time.monotonic() - start < TIMEOUT:
        st = status()
        if converged(st):
            return time.monotonic() - start, st
        time.sleep(0.1)
    print(f'{label} NOT CONVERGED after {TIMEOUT}s: {summary(status())}', flush=True)
    return None, None


# warm up: wait for first sync (full snapshot) and tasks to settle
for _ in range(120):
    st = status()
    if st.get('OmDeltaRequest', {}).get('lastUpdatedSeqNumber', 0) > 0 or \
            st.get('OmSnapshotRequest', {}).get('lastUpdatedSeqNumber', 0) > 0:
        break
    trigger()
    time.sleep(2)
print('tasks:', sorted(om_tasks(status())), flush=True)
wait_converged('warmup')

robot_fail = any_fail = window_seen = stuck = trig_false = 0
conv_times = []
for i in range(1, ITERATIONS + 1):
    subprocess.run(['ozone', 'freon', 'ockg', '-n', '20', '-t', '2', '-p', f'it{i}'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    time.sleep(2)
    before = status()['OmDeltaRequest']['lastUpdatedSeqNumber']
    t = trigger()
    if t != 'true':
        # a scheduled sync is already running, delta may not move after this trigger
        trig_false += 1
        wait_converged(f'iter {i} (trigger false)')
        continue
    # same as the robot test: read once right after trigger
    st = status()
    rf = mismatched(st, ROBOT_NAMES)
    af = mismatched(st)
    robot_fail += bool(rf)
    any_fail += bool(af)
    if af:
        print(f'iter {i} immediate mismatch robot={rf} all={af}: {summary(st)}', flush=True)
    # keep reading quickly to see if the window shows up and whether tasks catch up
    start = time.monotonic()
    seen = bool(af)
    ok = False
    while time.monotonic() - start < TIMEOUT:
        st = status()
        moved = st['OmDeltaRequest']['lastUpdatedSeqNumber'] != before
        if moved and mismatched(st):
            seen = True
        if moved and converged(st):
            ok = True
            break
        time.sleep(0.005)
    window_seen += seen
    if ok:
        conv_times.append(time.monotonic() - start)
    else:
        stuck += 1
        print(f'iter {i} STUCK delta_before={before}: {summary(status())}', flush=True)
    if i % 20 == 0:
        print(f'progress {i}: robot_fail={robot_fail} any_fail={any_fail} window_seen={window_seen} stuck={stuck}',
              flush=True)

conv_times.sort()
med = conv_times[len(conv_times) // 2] if conv_times else -1
mx = conv_times[-1] if conv_times else -1
print(f'RESULT iterations={ITERATIONS} trigger_false={trig_false} robot_check_fail={robot_fail} '
      f'any_task_fail={any_fail} window_seen={window_seen} stuck={stuck} '
      f'converge_median={med:.3f}s converge_max={mx:.3f}s', flush=True)
sys.exit(1 if stuck else 0)
