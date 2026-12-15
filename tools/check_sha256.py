"""Check a `<file>.sha256` file against the file it names: the text is `<64 hex digits>  <file name>` and the digits are the
SHA-256 of that file (next to the .sha256 file). Run by the package workflow before the file is attached, so a checksum a
person cannot use is never published.

Usage:  python tools/check_sha256.py fNIRS-Experiment-v1.1.0-mac-apple-silicon.dmg.sha256
"""
import hashlib
import os
import re
import sys

LINE = re.compile(r"([0-9a-f]{64})  ([^/\\\s]+)\n?\Z")


def problem(sha_file):
    """-> None when the file is right, else a sentence saying what is wrong."""
    with open(sha_file, encoding="utf-8") as f:
        found = LINE.match(f.read())
    if not found:
        return "the .sha256 file is not '<64 hex digits>  <file name>' on one line"
    digest, name = found.groups()
    if name + ".sha256" != os.path.basename(sha_file):
        return f"the .sha256 file names {name}, which is not the file it belongs to"
    file_path = os.path.join(os.path.dirname(sha_file), name)
    if not os.path.isfile(file_path):
        return f"the file {name} is not next to its .sha256 file"
    with open(file_path, "rb") as f:
        real = hashlib.sha256(f.read()).hexdigest()
    return None if real == digest else f"the digits are not the SHA-256 of {name}"


def main(argv) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    said = problem(argv[1])
    print(said or "the .sha256 file matches its file")
    return 1 if said else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
