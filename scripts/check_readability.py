"""Check source hygiene without exposing file names or private values."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {".py", ".sql", ".md", ".json", ".yaml", ".yml", ".toml", ".txt"}
TEXT_NAMES = {".editorconfig", ".gitignore", "pre-push"}


def check_text(name, raw):
    path = Path(name)
    if path.suffix not in TEXT_SUFFIXES and path.name not in TEXT_NAMES:
        return []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["Non-UTF-8 text"]
    issues = []
    if "\r" in text:
        issues.append("Use LF line endings")
    if text and not text.endswith("\n"):
        issues.append("Missing final newline")
    if text.startswith("\ufeff"):
        issues.append("Unexpected UTF-8 BOM")
    for line in text.splitlines():
        if line.endswith((" ", "\t")) and path.suffix != ".md":
            issues.append("Trailing whitespace")
        if "\t" in line and path.suffix in {".sql", ".py", ".json", ".yaml", ".yml"}:
            issues.append("Tabs in source")
        if path.suffix == ".sql" and len(line) > 120:
            issues.append("SQL line exceeds 120 characters")
    return issues


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    issues = []
    for name in filter(None, tracked):
        path = ROOT / name
        if path.is_symlink():
            issues.append("Symlink requires reviewed exception")
            continue
        issues.extend(check_text(name, path.read_bytes()))
    for reason in sorted(set(issues)):
        print(f"FAIL: {reason} ({issues.count(reason)} occurrences; paths redacted)")
    if not issues:
        print("PASS: text encoding, whitespace, SQL line lengths and tracked-file hygiene")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
