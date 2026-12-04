"""ALC289, AppleALC and SimpleHDA audio checks."""
from __future__ import annotations

import math
import re
import struct
import time
import wave

from .hwtest_common import (HWTEST_OUT, Context, ioreg_plist, kext_loaded,
                            kext_version, root_props, run, sp_json)


def test_audio(ctx: Context, loaded_text: str) -> None:
    ctx.section = "Audio"

    ctx.check("SimpleHDA", kext_loaded("cn.laobamac.SimpleHDA", loaded_text),
              kext_version("cn.laobamac.SimpleHDA", loaded_text) or "not loaded")
    root = root_props()
    state = root.get("SimpleHDAState")
    ctx.check("SimpleHDA state", state == "stack-registered",
              state or "not reported")

    audio = (sp_json("SPAudioDataType") or {}).get("SPAudioDataType", [{}])[0]
    items = audio.get("_items", [])
    out_dev = next((device for device in items
                    if device.get("coreaudio_default_audio_output_device")
                    == "spaudio_yes"), None)
    in_dev = next((device for device in items
                   if device.get("coreaudio_default_audio_input_device")
                   == "spaudio_yes"), None)
    ctx.check("Default output", out_dev is not None,
              f"{out_dev.get('_name')} {out_dev.get('coreaudio_device_srate')} Hz"
              if out_dev else "none")
    ctx.check("Default input", in_dev is not None,
              f"{in_dev.get('_name')} {in_dev.get('coreaudio_device_srate')} Hz"
              if in_dev else "none")

    codecs = ioreg_plist("IOHDACodecDevice")
    codec_ids = [codec.get("IOHDACodecVendorID") for codec in codecs]
    ctx.check("ALC289 codec", 283902601 in codec_ids, f"codec IDs {codec_ids}")

    route = HWTEST_OUT / "audio_route"
    rc, prev_out, _ = run([str(route), "get-output"], timeout=10)
    prev_out = prev_out.strip()
    rc, prev_in, _ = run([str(route), "get-input"], timeout=10)
    prev_in = prev_in.strip()
    ctx.info("Audio route", f"output={prev_out or '?'} input={prev_in or '?'}")

    # tone on the internal speakers, then the codec registers
    tone = HWTEST_OUT / "tone.wav"
    if not tone.is_file():
        with wave.open(str(tone), "wb") as handle:
            handle.setnchannels(2)
            handle.setsampwidth(2)
            handle.setframerate(48000)
            frames = bytearray()
            for index in range(int(48000 * 1.5)):
                value = int(12000 * math.sin(2 * math.pi * 440 * index / 48000))
                frames += struct.pack("<hh", value, value)
            handle.writeframes(bytes(frames))

    alc = HWTEST_OUT / "alc-verb"
    regs = {}
    run([str(route), "set-output", "Built-in Output"], timeout=10)
    time.sleep(0.5)
    try:
        rc, _, err = run(["afplay", str(tone)], timeout=20)
        ctx.check("Tone playback (speakers)", rc == 0,
                  "afplay ok" if rc == 0 else err.strip()[:80])
        for nid, verb in (("0x14", "0x0F0C"), ("0x14", "0x0F07"),
                          ("0x02", "0x0F05"), ("0x14", "0x0F05")):
            rc, out, _ = run([str(alc), nid, verb, "0"], timeout=10)
            match = re.search(r"0x([0-9a-fA-F]{8})", out)
            regs[(nid, verb)] = int(match.group(1), 16) if match else None
    finally:
        if prev_out and prev_out != "Built-in Output":
            run([str(route), "set-output", prev_out], timeout=10)

    ctx.check("EAPD (0x14 0xF0C)", regs.get(("0x14", "0x0F0C")) == 0x02,
              f"0x{regs.get(('0x14','0x0F0C')) or 0:02x}")
    ctx.check("Pin output (0x14 0xF07)", regs.get(("0x14", "0x0F07")) == 0x40,
              f"0x{regs.get(('0x14','0x0F07')) or 0:02x}")
    ctx.check("AFG power (0x02 0xF05)", regs.get(("0x02", "0x0F05")) == 0x00,
              f"0x{regs.get(('0x02','0x0F05')) or 0:02x}")
    ctx.check("Speaker power (0x14 0xF05)", regs.get(("0x14", "0x0F05")) == 0x00,
              f"0x{regs.get(('0x14','0x0F05')) or 0:02x}")

    # mic capture: current default, then the internal mic
    def record_rms(label, device=None):
        rec = HWTEST_OUT / f"mic-{label}.wav"
        if device:
            run([str(route), "set-input", device], timeout=10)
            time.sleep(0.5)
        try:
            rc, out, err = run([str(HWTEST_OUT / "audio_rec"), str(rec), "2"],
                               timeout=20)
            if rc != 0 or not rec.is_file():
                detail = (err or out).strip().splitlines()
                ctx.add(f"Microphone ({label})",
                        "WARN" if rc == 2 else "FAIL",
                        detail[-1] if detail else "recorder failed")
                return
            with wave.open(str(rec), "rb") as handle:
                frames = handle.getnframes()
                data = handle.readframes(frames)
            values = struct.unpack(f"<{len(data)//2}h", data)
            rms = math.sqrt(sum(value * value for value in values)
                            / max(len(values), 1))
            peak = max((abs(value) for value in values), default=0)
            ctx.check(f"Microphone ({label})", rms > 50,
                      f"RMS {rms:.0f}, peak {peak}, {frames} frames",
                      warn=(label == "default"))
        finally:
            if device and prev_in and prev_in != device:
                run([str(route), "set-input", prev_in], timeout=10)

    record_rms("default")
    record_rms("internal", "Built-in Input")

    ctx.check("AppleALC", kext_loaded("as.vit9696.AppleALC", loaded_text),
              kext_version("as.vit9696.AppleALC", loaded_text) or "not loaded",
              warn=True)
