# Research note - round 1.88.0 (2026-12-22)

Scope: the last "for 10/10" items from the HOME-4 audit that can be done
offline: make the MuMu port scan fast and remove the dead update code. Sources
were read on 2026-12-22.

## Sources

- Python docs, `concurrent.futures` — `ThreadPoolExecutor` and `Executor.map`:
  <https://docs.python.org/3/library/concurrent.futures.html> - a bounded
  `max_workers` pool runs I/O-bound waits in threads; `map` yields results in
  input order even when the workers finish out of order.
- SuperFastPython, "How to Develop a Multithreaded Port Scanner in Python":
  <https://superfastpython.com/threadpoolexecutor-port-scanner/> - a thread
  pool is the right tool for port probes: each probe waits on the network, not
  on the CPU.
- LearnCybers, "Build a Python Port Scanner: Sockets, Threading and Asyncio"
  (2026-09-24): <https://learncybers.com/python-pentesters-build-port-scanner/> -
  keep the worker count modest, sort the results, and never leave a probe
  without a timeout.
- Python-Automation-for-Security, common mistakes:
  <https://github.com/armourinfosec/Python-for-Security-Professionals/blob/main/Python-Automation-for-Security/Readme.md> -
  always pass an argument list, always set a timeout, bound concurrency.
- MaaAssistantArknights PR 19589, "wait for the adb server to find the
  emulator": <https://github.com/MaaAssistantArknights/MaaAssistantArknights/pull/19589> -
  on machines where closed ports are not refused at once, each unopened port
  can hang about two seconds; probing ports one by one makes the wait add up.
- AOSP adb commit "Handle adb connect in a thread":
  <https://android.googlesource.com/platform/system/core/+/1c45ee9%5E%21/> -
  the adb server handles `adb connect` requests in a service thread, so
  several connect requests can be in flight at once.
- MuMu Player ADB port setup (MAS docs, 2026-09-04):
  <https://automationmacro.com/docs/mumu-setup-guide> - MuMu 12 uses 16384 and
  adds 32 per instance; 7555 and the 5555 range come from older MuMu versions.
- Python docs, `subprocess` — Windows `CREATE_NO_WINDOW`:
  <https://docs.python.org/3/library/subprocess.html#subprocess.CREATE_NO_WINDOW> -
  keeps every adb child process hidden on Windows.

## What was slow in 1.87.0

`scan_ports` looped over 35 ports (`16384-16415`, `7555`, `5555`, `21503`) and
ran `adb connect` for each one, then `adb -s <serial> get-state` for the ones
that answered. Each call had a 4 s timeout. When a port hangs instead of
refusing the connection, the whole scan waits for it before trying the next
port: 35 x 4 s = 140 s worst case for `GET /api/devices`, which backs the
**scan ports** and **auto** buttons.

## Gap chosen for this round

- **Parallel port scan** - `_probe_port` does one port (connect + get-state);
  `scan_ports` runs it in a `ThreadPoolExecutor` with `SCAN_WORKERS = 8`
  workers and `pool.map`, so rows stay in port order. Worst case drops to
  about 5 batches x 4 s = 20 s, and the normal case (closed ports refuse at
  once) finishes in well under a second. A timed-out port is skipped like any
  other miss.
- **Scan time in the hint** - the Device card shows `found 1 emulator(s) in
  0.2s: 16384 (device)` so the speed is visible.
- **Dead update code removed** - `swap_program` (replaced the whole program
  folder) and `POST /api/update/download` had no caller in the product after
  1.86.0 added `crkwraith/updater.py`. Both are gone; `POST /api/update/apply`
  and `GET /api/update` stay.

Nothing here talks to the game, MuMu or the network: the tests use a fake
`subprocess.run` and the synthetic demo device.
