"""Live Deep Idle sleep/wake and post-wake audio checks."""
from __future__ import annotations

import re
import time

from .hwtest_common import HWTEST_OUT, Context, run
from .paths import ROOT


def test_sleep_live(ctx: Context) -> None:
    ctx.section = "Sleep / wake (live)"
    if not ctx.have_sudo:
        ctx.add("Live sleep", "SKIP", "sudo -n unavailable")
        return

    wake = time.strftime("%m/%d/%y %H:%M:%S",
                         time.localtime(time.time() + 25))
    rc, out, err = run(["pmset", "schedule", "wake", wake], timeout=15, sudo=True)
    if rc != 0:
        ctx.add("Schedule wake", "WARN", (err or out).strip())
        return
    ctx.info("Scheduled wake", wake)

    rc, out, err = run(["pmset", "sleepnow"], timeout=15, sudo=True)
    if rc != 0:
        ctx.add("Live sleep", "WARN", (err or out).strip())
        return

    # pmset sleepnow returns immediately; the process is suspended.
    time.sleep(35)
    rc, log, _ = run(["pmset", "-g", "log"], timeout=30)
    recent = [line for line in log.splitlines()
              if "Entering Sleep state" in line or "Wake from" in line][-6:]
    ctx.check("Live sleep/wake", any("Wake from" in line for line in recent),
              f"{len(recent)} recent sleep/wake line(s)")

    rc, s0, _ = run(["bash", str(ROOT / "vendor" / "S0ixStandby" / "macos"
                                 / "s0ix-status.sh")], timeout=60)
    pc10 = re.search(r"S0ix \(SLP_S0\):\s*([0-9.]+) %", s0)
    count = re.search(r'"Sleep count"\s*=\s*(\d+)', s0)
    if pc10:
        ctx.check("Live S0ix residency", float(pc10.group(1)) >= 80,
                  f"{pc10.group(1)}% SLP_S0, "
                  f"{count.group(1) if count else '?'} sleep(s)")
    else:
        ctx.add("Live S0ix residency", "SKIP", "no residency data")

    # The speaker amp must come back after Deep Idle.  AppleALC replays the
    # wake verbs from the kext; a zero EAPD here means the hook did not run.
    alc = HWTEST_OUT / "alc-verb"
    if alc.is_file():
        regs = {}
        for nid, verb in (("0x14", "0x0F0C"), ("0x14", "0x0F07"),
                          ("0x14", "0x0F05")):
            rc, out, _ = run([str(alc), nid, verb, "0"], timeout=10)
            match = re.search(r"0x([0-9a-fA-F]{8})", out)
            regs[(nid, verb)] = int(match.group(1), 16) if match else None
        ctx.check("Audio after wake (EAPD)",
                  regs.get(("0x14", "0x0F0C")) == 0x02,
                  f"0x{regs.get(('0x14','0x0F0C')) or 0:02x}")
        ctx.check("Audio after wake (pin out)",
                  regs.get(("0x14", "0x0F07")) == 0x40,
                  f"0x{regs.get(('0x14','0x0F07')) or 0:02x}")
        ctx.check("Audio after wake (node D0)",
                  regs.get(("0x14", "0x0F05")) == 0x00,
                  f"0x{regs.get(('0x14','0x0F05')) or 0:02x}")
    else:
        ctx.add("Audio after wake", "SKIP", "alc-verb missing")
