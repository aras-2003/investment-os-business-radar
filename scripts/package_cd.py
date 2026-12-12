"""Shared entry point for the protected production workflow."""

import argparse
import os
import subprocess
import zipfile

from scripts.check_package_cd_protection import main as verify_protection
from scripts.release_packages import execute_package, require_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "deploy"))
    args = parser.parse_args()
    try:
        package = require_package(os.environ["BR_RELEASE_PACKAGE"])
    except (ValueError, KeyError):
        print("BLOCKED: package not admitted")
        return 1
    if args.mode == "verify":
        return verify_protection([])
    if package == "NBP":
        from scripts.rebind_nbp_release_evidence import prepare_environment

        try:
            prepare_environment(os.environ)
        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
            zipfile.BadZipFile,
        ):
            print("BLOCKED: REVIEWED_NBP_SCOPE_OR_EVIDENCE")
            return 1
    return execute_package(package)


if __name__ == "__main__":
    raise SystemExit(main())
