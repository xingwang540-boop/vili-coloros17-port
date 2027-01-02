"""Normalize the partition list used by the ROM builder and GitHub Actions."""
import sys

PARTITIONS = ("system", "system_ext", "product", "vendor")


def parse_targets(csv: str) -> list[str]:
    targets = [part.strip() for part in csv.split(",")]
    invalid = [part for part in targets if part not in PARTITIONS]
    if invalid:
        raise ValueError(f"Unknown or empty partition target: {invalid!r}")
    if len(targets) != len(set(targets)):
        raise ValueError("Duplicate partition target")
    return targets


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: rom_targets.py TARGETS")
    try:
        print(",".join(parse_targets(sys.argv[1])))
    except ValueError as error:
        raise SystemExit(f"ERROR: {error}")
