"""NVMe, partition and filesystem checks."""
from __future__ import annotations

import os
import time

from .hwtest_common import HWTEST_OUT, Context, run, sp_json


def test_storage(ctx: Context, quick: bool = False) -> None:
    ctx.section = "Storage / NVMe"

    nvme = (sp_json("SPNVMeDataType") or {}).get("SPNVMeDataType", [{}])
    item = {}
    if nvme and isinstance(nvme[0], dict):
        item = (nvme[0].get("_items") or [{}])[0]
    ctx.check("NVMe controller", bool(item), item.get("device_model", "not found"))
    ctx.check("NVMe link",
              item.get("spnvme_linkspeed") == "8.0 GT/s" and
              item.get("spnvme_linkwidth") == "x4",
              f"{item.get('spnvme_linkspeed','?')} "
              f"{item.get('spnvme_linkwidth','?')}")
    ctx.check("NVMe SMART", item.get("smart_status") == "Verified",
              item.get("smart_status", "?"))
    ctx.check("TRIM", item.get("spnvme_trim_support") == "Yes",
              item.get("spnvme_trim_support", "?"))

    rc, out, _ = run(["diskutil", "list"], timeout=30)
    ctx.check("disk0 present", "disk0" in out, "disk0")
    ctx.check("ESP present", "EFI ESP" in out or "disk0s1" in out, "disk0s1")
    ctx.check("Linux partition", "Linux Filesystem" in out or "disk0s2" in out,
              "disk0s2")
    ctx.check("APFS container", "Apple_APFS" in out or "disk1" in out,
              "disk0s3 / disk1")

    rc, df, _ = run(["df", "-h", "/"], timeout=15)
    lines = df.strip().splitlines()
    ctx.info("Root filesystem", lines[-1] if lines else "?")

    if not quick:
        testfile = HWTEST_OUT / "dd.bin"
        chunk = b"\0" * (1024 * 1024)
        try:
            start = time.perf_counter()
            with open(testfile, "wb") as handle:
                for _ in range(64):
                    handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            written = time.perf_counter()
            with open(testfile, "rb") as handle:
                while handle.read(1024 * 1024):
                    pass
            read = time.perf_counter()
            testfile.unlink()
            write_speed = 64 / (written - start)
            read_speed = 64 / (read - written)
            ctx.check("NVMe write speed", write_speed >= 200,
                      f"{write_speed:.0f} MB/s (64 MB)", warn=True)
            ctx.check("NVMe read speed", read_speed >= 500,
                      f"{read_speed:.0f} MB/s (64 MB)", warn=True)
        except OSError as exc:
            ctx.add("NVMe I/O", "FAIL", str(exc))
    else:
        ctx.add("NVMe I/O", "SKIP", "--quick")
