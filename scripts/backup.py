#!/usr/bin/env python3
"""
Problem 2.2 - Automated backup with success/failure reporting.

Creates a timestamped, gzip-compressed tar archive of a directory,
verifies it (SHA-256 checksum + tar integrity test), optionally copies it
to a remote host with rsync/scp or to a second local directory, prunes old
backups, and prints a clear success/failure report.

Exit codes: 0 = backup (and transfer, if requested) succeeded,
            1 = failure at any stage (details in the report).

Examples:
    python3 scripts/backup.py --source ~/data --dest ~/backups
    python3 scripts/backup.py --source /srv/app --dest /mnt/backups --keep 7
    python3 scripts/backup.py --source ~/data --dest ~/backups \\
        --remote user@backup.example.com:/srv/backups
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("backup")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_archive(source: Path, dest_dir: Path) -> Path:
    """Create <name>-<timestamp>.tar.gz of *source* inside *dest_dir*."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = dest_dir / f"{source.name}-{stamp}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, arcname=source.name)
    return archive


def verify_archive(archive: Path) -> str:
    """Integrity-check the tar and return its SHA-256 checksum.

    Raises tarfile.TarError / OSError if the archive is unreadable, so a
    corrupt backup is reported as a failure instead of silently trusted.
    """
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()  # forces a full read of the index
        if not members:
            raise tarfile.TarError("archive contains no files")
    return sha256_of(archive)


def transfer_remote(archive: Path, remote: str) -> str:
    """Copy *archive* to user@host:/path via rsync, falling back to scp."""
    if shutil.which("rsync"):
        cmd = ["rsync", "-az", "--partial", str(archive), remote]
        tool = "rsync"
    elif shutil.which("scp"):
        cmd = ["scp", "-q", str(archive), remote]
        tool = "scp"
    else:
        raise RuntimeError("neither rsync nor scp found on PATH")
    logger.info("transferring via %s to %s", tool, remote)
    subprocess.run(cmd, check=True, timeout=3600)
    return tool


def prune_old_backups(dest_dir: Path, prefix: str, keep: int) -> list[Path]:
    """Keep the newest *keep* archives for *prefix*, delete the rest."""
    if keep <= 0:
        return []
    archives = sorted(dest_dir.glob(f"{prefix}-*.tar.gz"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    removed = []
    for old in archives[keep:]:
        old.unlink()
        checksum = old.with_suffix(old.suffix + ".sha256")
        checksum.unlink(missing_ok=True)
        removed.append(old)
    return removed


def run_backup(source: Path, dest_dir: Path, remote: str | None = None,
               keep: int = 0) -> dict:
    """Run the full backup pipeline; returns a report dict.

    Never raises for expected failures - they are captured in the report
    so callers (cron, CI) get a structured success/failure result.
    """
    report: dict = {"source": str(source), "success": False}
    try:
        if not source.is_dir():
            raise NotADirectoryError(f"source is not a directory: {source}")

        archive = create_archive(source, dest_dir)
        checksum = verify_archive(archive)
        # Sidecar checksum file lets anyone verify the archive later with
        # `sha256sum -c <archive>.sha256`.
        archive.with_suffix(archive.suffix + ".sha256").write_text(
            f"{checksum}  {archive.name}\n")

        report.update({
            "archive": str(archive),
            "size_bytes": archive.stat().st_size,
            "sha256": checksum,
            "verified": True,
        })

        if remote:
            report["transfer_tool"] = transfer_remote(archive, remote)
            report["remote"] = remote

        removed = prune_old_backups(dest_dir, source.name, keep)
        report["pruned"] = [str(p) for p in removed]
        report["success"] = True
    except Exception as exc:  # noqa: BLE001 - report, don't crash silently
        report["error"] = f"{type(exc).__name__}: {exc}"
        logger.error("backup failed: %s", report["error"])
    return report


def format_report(report: dict) -> str:
    if report["success"]:
        lines = [
            "BACKUP SUCCESS",
            f"  source:   {report['source']}",
            f"  archive:  {report['archive']}",
            f"  size:     {report['size_bytes'] / 1e6:.2f} MB",
            f"  sha256:   {report['sha256']}",
            "  verified: yes (tar integrity + checksum sidecar written)",
        ]
        if report.get("remote"):
            lines.append(f"  remote:   {report['remote']} "
                         f"(via {report['transfer_tool']})")
        if report.get("pruned"):
            lines.append(f"  pruned:   {len(report['pruned'])} old backup(s)")
        return "\n".join(lines)
    return (f"BACKUP FAILURE\n  source: {report['source']}\n"
            f"  error:  {report.get('error', 'unknown')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--source", required=True,
                        help="Directory to back up")
    parser.add_argument("--dest", required=True,
                        help="Local directory to write the archive into")
    parser.add_argument("--remote",
                        help="Optional user@host:/path to rsync/scp the "
                             "archive to after creation")
    parser.add_argument("--keep", type=int, default=0,
                        help="Keep only the newest N backups (0 = keep all)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stderr)
    report = run_backup(Path(args.source).expanduser(),
                        Path(args.dest).expanduser(),
                        remote=args.remote, keep=args.keep)
    print(format_report(report))
    return 0 if report["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
