"""Validate three exact reviewed historical fingerprints; fail closed on additions."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEWED = (
    "9752a5aaa447e27138f0021bd6f911845baeffe4:"
    "architecture/NBP-DAILY-SIX-CURRENCY.md:"
    "generic-api-key:111\n"
    "eebcdf413c54966cd53538203b9e2d1d83e423ba:"
    ".gitleaksignore:generic-api-key:1\n"
    "aab7797e800a4c47f42e472110696ed629474e49:"
    "tests/fixtures/p07_etfiq_monitor_patch_parity.sql:"
    "generic-api-key:33"
)


def valid_ignore(path):
    return (
        path.is_file()
        and not path.is_symlink()
        and path.read_bytes() == (REVIEWED + "\n").encode("ascii")
    )


def main():
    if not valid_ignore(ROOT / ".gitleaksignore"):
        print("FAIL: historical scanner exception file differs from reviewed exact scope")
        return 1
    print("PASS: three reviewed commit-scoped fingerprints")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
