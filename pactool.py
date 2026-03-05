import os
import struct
import argparse
import shutil


ENTRY_SIZE = 0x4C
TABLE_START = 0x10
OFFSET_FIXUP = 0x10


class PacEntry:
    def __init__(self, name, size, stored_offset, unknown, entry_offset):
        self.name = name
        self.size = size
        self.stored_offset = stored_offset
        self.true_offset = stored_offset + OFFSET_FIXUP
        self.unknown = unknown
        self.entry_offset = entry_offset


def read_null_terminated_string(raw):
    return raw.split(b'\x00', 1)[0].decode('utf-8', errors='ignore')


def parse_toc(f):
    entries = []

    f.seek(0)
    f.seek(TABLE_START)

    first_true_offset = None

    while True:
        entry_offset = f.tell()
        entry_data = f.read(ENTRY_SIZE)

        if len(entry_data) < ENTRY_SIZE:
            break

        name_raw = entry_data[0:0x40]
        size = struct.unpack("<I", entry_data[0x40:0x44])[0]
        unknown = entry_data[0x44:0x48]
        stored_offset = struct.unpack("<I", entry_data[0x48:0x4C])[0]

        true_offset = stored_offset + OFFSET_FIXUP

        if first_true_offset is None:
            first_true_offset = true_offset

        if entry_offset >= first_true_offset:
            break

        name = read_null_terminated_string(name_raw)

        if not name:
            break

        entries.append(
            PacEntry(name, size, stored_offset, unknown, entry_offset)
        )

    return entries, first_true_offset


def extract_pac(pac_path, output_dir):
    with open(pac_path, "rb") as f:
        entries, table_end = parse_toc(f)

        print(f"[+] Found {len(entries)} entries")
        os.makedirs(output_dir, exist_ok=True)

        for entry in entries:
            f.seek(entry.true_offset)
            data = f.read(entry.size)

            out_path = os.path.join(output_dir, entry.name)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)

            with open(out_path, "wb") as out_file:
                out_file.write(data)

            print(f"[EXTRACT] {entry.name} ({entry.size} bytes)")


def repack_pac(original_pac, input_dir, output_pac):
    with open(original_pac, "rb") as f:
        original_data = f.read()

    with open(original_pac, "rb") as f:
        entries, table_end = parse_toc(f)

    new_entries = []
    file_data_blocks = []

    current_offset = table_end

    for entry in entries:
        file_path = os.path.join(input_dir, entry.name)

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Missing file for repack: {entry.name}")

        with open(file_path, "rb") as file:
            data = file.read()

        new_size = len(data)

        new_stored_offset = current_offset - OFFSET_FIXUP

        new_entries.append((entry.name, new_size, entry.unknown, new_stored_offset))
        file_data_blocks.append(data)

        print(f"[REPACK] {entry.name} old={entry.size} new={new_size}")

        current_offset += new_size

    with open(output_pac, "wb") as out:
        # Write first 0x10 reserved bytes
        out.write(original_data[:TABLE_START])

        # Write updated table
        for name, size, unknown, stored_offset in new_entries:
            name_bytes = name.encode("utf-8")
            name_bytes = name_bytes.ljust(0x40, b'\x00')[:0x40]

            out.write(name_bytes)
            out.write(struct.pack("<I", size))
            out.write(unknown)
            out.write(struct.pack("<I", stored_offset))

        # Write file data
        for block in file_data_blocks:
            out.write(block)

    print(f"[+] Repacked to {output_pac}")


def main():
    parser = argparse.ArgumentParser(description="PAC Extract/Repack Tool")
    parser.add_argument("pac", help="Input PAC file")
    parser.add_argument("--extract", metavar="DIR", help="Extract to directory")
    parser.add_argument("--repack", metavar="DIR", help="Repack from directory")
    parser.add_argument("--output", help="Output PAC (for repack)")

    args = parser.parse_args()

    if args.extract:
        extract_pac(args.pac, args.extract)

    elif args.repack:
        if not args.output:
            raise ValueError("Repack requires --output")
        repack_pac(args.pac, args.repack, args.output)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()