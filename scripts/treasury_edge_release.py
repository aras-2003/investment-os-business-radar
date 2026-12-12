"""Pinned public Treasury Edge worker, without release or activation authority."""

import io
import zipfile

from scripts.release_evidence import SHA, digest, read_commit_file

SLUG = "br-treasury-worker-v1"
TEST_SLUG = "br-treasury-worker-v1-cd-test"
ENTRYPOINT = "treasury_worker_entrypoint_v1.ts"
PINNED = {
    ENTRYPOINT: "117a1f2798310b71b394a88b3df643213305265bdd92da340d247e41d9c52370",
    "treasury_worker_v1.ts": "3025caf70690ac73e46eedab42e1d1c042403b413a27cc193a61a24b3cda5330",
}
SOURCE = tuple(PINNED)
MANIFEST = "".join(f"{name}:{sha}\n" for name, sha in sorted(PINNED.items()))
CANDIDATE_SHA256 = digest(MANIFEST.encode())


def prepare(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid Treasury worker commit")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, expected in sorted(PINNED.items()):
            raw = read(commit, "infrastructure/supabase/" + name)
            if not 0 < len(raw) <= 128 * 1024 or digest(raw) != expected:
                raise ValueError("Treasury worker source drift")
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw)
    return stream.getvalue()
