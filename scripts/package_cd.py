"""Shared entry point for the protected production workflow."""

import argparse
import os
import subprocess
import zipfile

from scripts.check_package_cd_protection import main as verify_protection
from scripts.check_release_credentials import credential_errors
from scripts.private_release_registry import prepare_evidence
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
    try:
        prepare_evidence(os.environ, package)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        print("BLOCKED: PRIVATE_RELEASE_REGISTRY_UNAVAILABLE_OR_INVALID")
        return 1
    errors = credential_errors(os.environ)
    if package == "NBP" and "EVIDENCE_MISSING" not in errors:
        from scripts.rebind_nbp_release_evidence import EvidenceError, prepare_environment

        try:
            prepare_environment(os.environ)
        except EvidenceError as error:
            errors.append(str(error))
        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
            subprocess.SubprocessError,
            zipfile.BadZipFile,
        ):
            errors.append("EVIDENCE_REBIND_FAILED")
    if errors:
        for code in errors:
            print(f"BLOCKED: {code}")
        return 1
    return execute_package(package)


if __name__ == "__main__":
    raise SystemExit(main())
