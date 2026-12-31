"""Issue expiring local client credentials. Restart the API after changing grants."""
import argparse
import hashlib
import os
import secrets
import stat
import time
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from src.contracts.schemas import PatientID


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    can_review: bool = False
    organization_id: PatientID = "local"
    devices: frozenset[PatientID] = frozenset()
    actor: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    digest: str = Field(pattern=r"^[a-f0-9]{64}$", repr=False)
    expires: int
    patients: frozenset[PatientID] = Field(min_length=1)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def private_text(path: Path) -> str:
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise ValueError("Expected a private, owner-only regular file")
    return path.read_text(encoding="utf-8").strip()


def load_grants() -> tuple[Grant, ...]:
    folder = os.getenv("COSMOS_GRANTS_DIR")
    if not folder:
        return ()
    root = Path(folder)
    if not root.is_dir() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("Use an owner-only grants directory")
    try:
        grants = tuple(Grant.model_validate_json(private_text(p)) for p in root.glob("*.json"))
    except ValueError:
        raise ValueError("Invalid grant file or permissions") from None
    if len({g.digest for g in grants}) != len(grants) or len({g.actor for g in grants}) != len(grants):
        raise ValueError("Duplicate credential or actor")
    return grants


def issue(root: Path, actor: str, patients: frozenset[str], hours: int = 8, *, devices=frozenset(), organization_id="local", can_review=False) -> Path:
    """Separate server grants from the client's raw token. Never print a token."""
    if not 1 <= hours <= 24:
        raise ValueError("Choose a lifetime of 1–24 hours")
    token = secrets.token_urlsafe(32)
    grant = Grant(actor=actor, can_review=can_review, devices=devices, organization_id=organization_id, digest=digest(token), patients=patients,
                  expires=int(time.time()) + hours * 3600)
    for folder in (root, root / "grants", root / "clients"):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (folder.is_symlink() or folder.stat().st_uid != os.getuid()
                or folder.stat().st_mode & 0o077):
            raise ValueError("Use a private credential directory (0700)")
    client = root / "clients" / f"{actor}.token"
    server = root / "grants" / f"{actor}.json"
    for path, content in ((client, token), (server, grant.model_dump_json())):
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(content + "\n")
        except OSError:
            if path == server:
                client.unlink()
            raise
    return client


if __name__ == "__main__":
    from src.db import PatientIsolatedRepository

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actor", help="Non-identifying local client label")
    parser.add_argument("patients", nargs="+", help="Explicit active SCI IDs")
    parser.add_argument("--hours", type=int, default=8)
    parser.add_argument("--root", type=Path, default=Path.home() / ".config/cosmos")
    parser.add_argument("--organization", default="local")
    parser.add_argument("--device", action="append", default=[], help="Allow simulated recording on this device")
    parser.add_argument("--review", action="store_true", help="Allow clinician review of assigned drafts")
    args = parser.parse_args()
    allowed = frozenset(args.patients)
    if not allowed <= {row.patient_id for row in PatientIsolatedRepository().list_patients()}:
        parser.error("Only active SCI patients are permitted")
    print("Client token file:", issue(args.root, args.actor, allowed, args.hours, devices=frozenset(args.device),
                                      organization_id=args.organization, can_review=args.review))
