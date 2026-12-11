"""Read-only inspection of G3 build artifacts and saved partition metadata."""

import argparse
import functools
import hashlib
import json
import operator
from pathlib import Path
import re
import struct
import subprocess
import zlib


def partition_entries(raw):
    entries = []
    for pos in range(0, min(len(raw), 0xC00), 32):
        magic = struct.unpack_from("<H", raw, pos)[0]
        if magic == 0xEBEB:
            if hashlib.md5(raw[:pos]).digest() != raw[pos + 16:pos + 32]:
                raise ValueError("Partition table MD5 checksum does not match")
            break
        if magic == 0xFFFF:
            break
        if magic != 0x50AA:
            raise ValueError(f"Unexpected partition magic at {pos:#x}: {magic:#x}")
        _, ptype, subtype, offset, size, label, flags = struct.unpack_from("<HBBII16sI", raw, pos)
        entries.append({
            "name": label.rstrip(b"\x00").decode("ascii"),
            "type": ptype,
            "subtype": subtype,
            "offset": hex(offset),
            "size": hex(size),
            "size_bytes": size,
            "flags": flags,
        })
    return entries


def image_header(raw):
    if len(raw) < 32 or raw[0] != 0xE9:
        raise ValueError("Missing ESP application image header at byte 0")
    modes = {0: "QIO", 1: "QOUT", 2: "DIO", 3: "DOUT", 4: "FAST_READ", 5: "SLOW_READ"}
    sizes = {0: "1MB", 1: "2MB", 2: "4MB", 3: "8MB", 4: "16MB", 5: "32MB", 6: "64MB", 7: "128MB"}
    frequencies = {0: 40, 1: 26, 2: 20, 0xF: 80}
    result = {
        "magic": hex(raw[0]),
        "segments": raw[1],
        "flash_mode": modes.get(raw[2], str(raw[2])),
        "flash_size": sizes.get(raw[3] >> 4, str(raw[3] >> 4)),
        "flash_frequency_mhz": frequencies.get(raw[3] & 0xF),
        "entry_point": hex(struct.unpack_from("<I", raw, 4)[0]),
        "chip_id": struct.unpack_from("<H", raw, 12)[0],
        "hash_appended": raw[23] == 1,
    }
    # The ESP app descriptor sits at the first segment's start.
    if struct.unpack_from("<I", raw, 32)[0] == 0xABCD5432:
        desc = raw[32:288]
        def cstr(start, size):
            return desc[start:start + size].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        result["app_descriptor"] = {
            "secure_version": struct.unpack_from("<I", desc, 4)[0],
            "version": cstr(16, 32),
            "project_name": cstr(48, 32),
            "time": cstr(80, 16),
            "date": cstr(96, 16),
            "idf_version": cstr(112, 32),
            "elf_sha256": desc[144:176].hex(),
        }
    result["application_descriptor_present"] = "app_descriptor" in result
    result["target_is_esp32s3"] = result["chip_id"] == 9
    cursor = 24
    checksum = 0xEF
    for _ in range(result["segments"]):
        _, length = struct.unpack_from("<II", raw, cursor)
        cursor += 8
        if cursor + length > len(raw):
            raise ValueError("Application segment exceeds file size")
        checksum = functools.reduce(operator.xor, raw[cursor:cursor + length], checksum)
        cursor += length
    checksum_offset = cursor + 15 - (cursor % 16)
    result["checksum_valid"] = raw[checksum_offset] == checksum
    image_end = checksum_offset + 1
    if result["hash_appended"]:
        result["appended_digest_valid"] = hashlib.sha256(raw[:image_end]).digest() == raw[image_end:image_end + 32]
        image_end += 32
    result["image_length_bytes"] = image_end
    result["trailing_bytes"] = len(raw) - image_end
    return result


def cap_disassembly(elf, tool_dir):
    nm = tool_dir / "xtensa-esp32s3-elf-nm.exe"
    objdump = tool_dir / "xtensa-esp32s3-elf-objdump.exe"
    symbols = subprocess.run([str(nm), "-S", "-n", "--defined-only", str(elf)], capture_output=True, text=True, check=True).stdout
    targets = {}
    for suffix, label in (("SX126xInterfaceI6SX1262E10reinitChipEv", "reinitChip"), ("SX126xInterfaceI6SX1262E18programModemParamsEv", "programModemParams")):
        matches = [line for line in symbols.splitlines() if suffix in line]
        if len(matches) != 1:
            targets[label] = {"symbol_matches": matches, "status": "manual review required"}
            continue
        address, size, kind, symbol = matches[0].split(maxsplit=3)
        start, count = int(address, 16), int(size, 16)
        body = subprocess.run([str(objdump), "-C", "-d", f"--start-address={start}", f"--stop-address={start + count}", str(elf)], capture_output=True, text=True, check=True).stdout
        lines = body.splitlines()
        evidence = []
        for index, line in enumerate(lines):
            if "RadioInterface::limitPower" in line:
                context = lines[max(0, index - 12): index + 2]
                argument_verified = any(re.search(r"movi(?:\.n)?\s+a11,\s*(?:22|0x16)\b", item) for item in context)
                # Xtensa's mixed instruction widths can desynchronize objdump
                # after padding. Re-enter at an actual branch target near the call.
                if not argument_verified:
                    call_address = int(line.split(":", 1)[0].strip(), 16)
                    branch_targets = {
                        int(match.group(1), 16)
                        for item in lines
                        for match in re.finditer(r"\b([0-9a-f]{8}) <SX126xInterface<SX1262>::", item)
                        if call_address - 24 <= int(match.group(1), 16) < call_address
                    }
                    for target in sorted(branch_targets, reverse=True):
                        aligned = subprocess.run([str(objdump), "-C", "-d", f"--start-address={target}", f"--stop-address={call_address + 4}", str(elf)], capture_output=True, text=True, check=True).stdout.splitlines()
                        if any(re.search(r"movi(?:\.n)?\s+a11,\s*(?:22|0x16)\b", item) for item in aligned) and any("RadioInterface::limitPower" in item for item in aligned):
                            context = aligned
                            argument_verified = True
                            break
                evidence.append({
                    "context": context,
                    "argument_22_in_context": argument_verified,
                })
        targets[label] = {
            "symbol": symbol,
            "start": hex(start),
            "size": count,
            "calls": evidence,
            "status": "verified 22 argument" if evidence and all(item["argument_22_in_context"] for item in evidence) else "manual review required",
        }
    return targets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rom-prefix", type=Path)
    parser.add_argument("--partition-bin", type=Path)
    parser.add_argument("--app", type=Path)
    parser.add_argument("--elf", type=Path)
    parser.add_argument("--tool-dir", type=Path)
    args = parser.parse_args()
    result = {}
    partitions = None
    if args.rom_prefix:
        # Never emit raw backup bytes, NVS fields, or other private content.
        prefix = args.rom_prefix.read_bytes()
        partitions = partition_entries(prefix[0x8000:0x8C00])
        result["saved_device_partitions"] = partitions
        ota = next((item for item in partitions if item["type"] == 1 and item["subtype"] == 0), None)
        if ota:
            base = int(ota["offset"], 16)
            selections = [{
                "sector_offset": hex(base + offset),
                "sequence": struct.unpack_from("<I", prefix, base + offset)[0],
                "state": struct.unpack_from("<I", prefix, base + offset + 24)[0],
                "crc": hex(struct.unpack_from("<I", prefix, base + offset + 28)[0]),
            } for offset in (0, 0x1000) if base + offset + 32 <= len(prefix)]
            for item in selections:
                calculated = zlib.crc32(struct.pack("<I", item["sequence"]), 0xFFFFFFFF)
                item["crc_valid"] = calculated == int(item["crc"], 16)
                item["valid_for_selection"] = item["crc_valid"] and item["sequence"] != 0xFFFFFFFF and item["state"] not in (3, 4)
            result["saved_ota_selection_metadata"] = selections
            valid = [item for item in selections if item["valid_for_selection"]]
            apps = sorted((item for item in partitions if item["type"] == 0 and 0x10 <= item["subtype"] < 0x20), key=lambda item: item["subtype"])
            if valid and apps:
                chosen = max(valid, key=lambda item: item["sequence"])
                selected = apps[(chosen["sequence"] - 1) % len(apps)]
                result["saved_selected_application"] = {"name": selected["name"], "offset": selected["offset"], "sequence": chosen["sequence"]}
    if args.partition_bin:
        result["build_partitions"] = partition_entries(args.partition_bin.read_bytes())
        if partitions is not None:
            result["partition_layout_matches_saved_device"] = partitions == result["build_partitions"]
        else:
            partitions = result["build_partitions"]
    if args.app:
        raw = args.app.read_bytes()
        result["application"] = {"file": str(args.app), "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), **image_header(raw)}
        if partitions:
            app0 = next((item for item in partitions if item["type"] == 0 and item["subtype"] == 0x10), None)
            if app0:
                result["application"]["app0_offset"] = app0["offset"]
                result["application"]["fits_app0"] = len(raw) <= app0["size_bytes"]
                result["application"]["app0_free_bytes"] = app0["size_bytes"] - len(raw)
    if args.elf:
        elfraw = args.elf.read_bytes()
        result["elf"] = {"file": str(args.elf), "size_bytes": len(elfraw), "sha256": hashlib.sha256(elfraw).hexdigest()}
        if args.app and "app_descriptor" in result["application"]:
            result["elf"]["descriptor_hash_matches"] = result["elf"]["sha256"] == result["application"]["app_descriptor"]["elf_sha256"]
        if args.tool_dir:
            result["compiled_cap"] = cap_disassembly(args.elf, args.tool_dir)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
