"""Acquire selected open, CC BY 4.0 Zenodo SCI source files without overwriting."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PROJECT_ROOT / "data" / "raw" / "real_sci_acquired"
REGISTRY_PATH = DATA_ROOT / "provenance_registry.json"
PREEXISTING_MANIFEST = DATA_ROOT / "download_manifest_zenodo.json"
DATASET_FILES = {
    10995944: ("PUBLIC DATASET EXOSTIM_clean.xlsx",),
    14713156: ("Data file S1.xlsx",),
    21930798: ("tSCS_dataset_tidy_v2.csv", "tSCS_dataset_README.txt"),
    24371659: ("PrePost_assessments_patients.xlsx", "README.md"),
}


class AcquisitionError(RuntimeError):
    """Raised when metadata, license, download, or integrity checks fail."""


def _read_url(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "Cosmos-Real-SCI-Acquisition/1.0"})
    try:
        with urlopen(request, timeout=60) as response:
            return response.read()
    except (HTTPError, URLError, TimeoutError) as exc:
        raise AcquisitionError(f"Unable to retrieve {url}: {exc}") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _prior_download_times() -> dict[str, tuple[str, str]]:
    prior: dict[str, tuple[str, str]] = {}
    if REGISTRY_PATH.is_file():
        with REGISTRY_PATH.open(encoding="utf-8") as stream:
            registry = json.load(stream)
        prior.update(
            {
                str(file_record.get("local_path", "")).replace("\\", "/"): (
                    file_record["downloaded_at_utc"],
                    (
                        "downloaded_by_script"
                        if file_record.get("download_date_basis")
                        == "preexisting_download_manifest"
                        and Path(file_record["local_path"]).parent.name.startswith(
                            "zenodo_"
                        )
                        else file_record.get(
                            "download_date_basis", "previous_registry"
                        )
                    ),
                )
                for dataset in registry.get("datasets", [])
                for file_record in dataset.get("files", [])
                if file_record.get("local_path")
                and file_record.get("downloaded_at_utc")
            }
        )
    if PREEXISTING_MANIFEST.is_file():
        with PREEXISTING_MANIFEST.open(encoding="utf-8") as stream:
            manifest = json.load(stream)
        timestamp = manifest.get("downloaded_at_utc")
        if isinstance(timestamp, str):
            for key, timestamp in {
                str(file_entry.get("local_path", "")).replace("\\", "/"): timestamp
                for dataset in manifest.get("datasets", [])
                for file_entry in dataset.get("files", [])
                if file_entry.get("local_path")
            }.items():
                prior.setdefault(key, (timestamp, "preexisting_download_manifest"))
    return prior


def _get_dataset(record_id: int) -> dict[str, Any]:
    payload = _read_url(f"https://zenodo.org/api/records/{record_id}")
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise AcquisitionError(
            f"Zenodo returned invalid JSON for record {record_id}."
        ) from exc


def _verify_license(record: dict[str, Any]) -> None:
    metadata = record.get("metadata", {})
    if metadata.get("access_right") != "open":
        raise AcquisitionError(
            f"Zenodo record {record.get('id')} is not openly accessible."
        )
    license_id = (metadata.get("license") or {}).get("id")
    if license_id != "cc-by-4.0":
        raise AcquisitionError(
            f"Zenodo record {record.get('id')} does not declare CC BY 4.0 "
            f"(found {license_id!r}); refusing automatic acquisition."
        )


def _acquire_file(
    *,
    record_id: int,
    record: dict[str, Any],
    file_metadata: dict[str, Any],
    destination: Path,
    prior_download_times: dict[str, tuple[str, str]],
) -> dict[str, Any]:
    filename = file_metadata["key"]
    expected_size = int(file_metadata["size"])
    expected_checksum = file_metadata.get("checksum", "")
    expected_md5 = (
        expected_checksum.split(":", 1)[1]
        if expected_checksum.startswith("md5:")
        else None
    )
    download_url = file_metadata["links"]["self"]
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        if destination.stat().st_size != expected_size:
            raise AcquisitionError(
                f"Existing file has unexpected size and will not be overwritten: "
                f"{destination}"
            )
        if expected_md5 and _md5(destination) != expected_md5:
            raise AcquisitionError(
                f"Existing file checksum differs from Zenodo; will not overwrite: "
                f"{destination}"
            )
        prior_acquisition = prior_download_times.get(
            destination.relative_to(PROJECT_ROOT).as_posix()
        )
        if prior_acquisition:
            acquired_at, acquisition_date_basis = prior_acquisition
        else:
            acquired_at = None
            acquisition_date_basis = "not_recorded"
    else:
        payload = _read_url(download_url)
        if len(payload) != expected_size:
            raise AcquisitionError(
                f"Downloaded size mismatch for Zenodo {record_id}/{filename}: "
                f"expected {expected_size}, received {len(payload)}."
            )
        if expected_md5 and hashlib.md5(payload).hexdigest() != expected_md5:
            raise AcquisitionError(
                f"Zenodo checksum mismatch for {record_id}/{filename}."
            )
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{destination.name}.",
            suffix=".part",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary.write(payload)
            temporary_path = Path(temporary.name)
        try:
            os.replace(temporary_path, destination)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            raise
        acquired_at = datetime.now(timezone.utc).isoformat()
        acquisition_date_basis = "downloaded_by_script"

    return {
        "filename": filename,
        "local_path": destination.relative_to(PROJECT_ROOT).as_posix(),
        "source_url": download_url,
        "source_record_url": record["links"]["self_html"],
        "downloaded_at_utc": acquired_at,
        "download_date_basis": acquisition_date_basis,
        "size_bytes": destination.stat().st_size,
        "zenodo_checksum": expected_checksum,
        "md5": _md5(destination),
        "sha256": _sha256(destination),
    }


def acquire(records: tuple[int, ...] | None = None) -> dict[str, Any]:
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    selected_ids = records if records is not None else tuple(DATASET_FILES)
    prior_download_times = _prior_download_times()
    registry: dict[str, Any] = {
        "registry_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "Zenodo public record API and per-file content URLs",
        "datasets": [],
    }

    for record_id in selected_ids:
        if record_id not in DATASET_FILES:
            raise AcquisitionError(f"Unconfigured Zenodo record: {record_id}")
        record = _get_dataset(record_id)
        _verify_license(record)
        record_metadata = record["metadata"]
        record_files = {item["key"]: item for item in record.get("files", [])}
        missing = sorted(set(DATASET_FILES[record_id]) - set(record_files))
        if missing:
            raise AcquisitionError(
                f"Zenodo {record_id} is missing configured file(s): "
                + ", ".join(missing)
            )

        destination_dir = DATA_ROOT / f"zenodo_{record_id}"
        files = [
            _acquire_file(
                record_id=record_id,
                record=record,
                file_metadata=record_files[filename],
                destination=destination_dir / filename,
                prior_download_times=prior_download_times,
            )
            for filename in DATASET_FILES[record_id]
        ]
        registry["datasets"].append(
            {
                "record_id": record_id,
                "doi": record.get("doi"),
                "title": record_metadata.get("title"),
                "publication_date": record_metadata.get("publication_date"),
                "access_right": record_metadata.get("access_right"),
                "license": (record_metadata.get("license") or {}).get("id"),
                "creators": record_metadata.get("creators", []),
                "source_record_url": record["links"]["self_html"],
                "dataset_description": record_metadata.get("description"),
                "files": files,
            }
        )

    temporary_registry = REGISTRY_PATH.with_suffix(".json.tmp")
    temporary_registry.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_registry, REGISTRY_PATH)
    return registry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record",
        type=int,
        action="append",
        help="Zenodo record ID; repeat to select. Defaults to all configured records.",
    )
    args = parser.parse_args()
    registry = acquire(tuple(args.record) if args.record else None)
    for dataset in registry["datasets"]:
        print(
            f"{dataset['doi']}: acquired and verified "
            f"{len(dataset['files'])} file(s)"
        )
    print(f"Provenance registry: {REGISTRY_PATH}")


if __name__ == "__main__":
    main()
