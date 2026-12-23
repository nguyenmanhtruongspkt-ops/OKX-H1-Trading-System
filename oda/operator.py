"""
ODA Operator V1.0
GitHub release package processor.

No AI coding.
No trading.
No automatic merge.
"""

import argparse
import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

INBOX = ROOT / "release" / "inbox"

ALLOWED_ROOTS = {
    "oda",
    "tests",
    "strategies",
    "config",
}

ALLOWED_FILES = {
    "backtest.py",
    "futures_v135.py",
    "download_history.py",
    "strategies.py",
    "requirements.txt",
}


def run(command):
    result = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr[-2000:]
        )

    return result.stdout.strip()


def safe_path(relative_path):

    path = Path(relative_path)

    if path.is_absolute():
        raise ValueError(
            "Absolute paths are prohibited"
        )

    if ".." in path.parts:
        raise ValueError(
            "Parent traversal prohibited"
        )

    if not path.parts:
        raise ValueError(
            "Empty path"
        )

    if (
        path.parts[0] not in ALLOWED_ROOTS
        and relative_path not in ALLOWED_FILES
    ):
        raise ValueError(
            f"Path not allowed: {relative_path}"
        )

    return path


def load_manifest():

    manifest_path = INBOX / "manifest.json"

    if not manifest_path.exists():
        raise FileNotFoundError(
            "release/inbox/manifest.json missing"
        )

    return json.loads(
        manifest_path.read_text(
            encoding="utf-8"
        )
    )


def validate_manifest(manifest):

    required = {
        "version",
        "description",
        "files",
    }

    if not required.issubset(manifest):
        raise ValueError(
            "Manifest missing required fields"
        )

    files = manifest["files"]

    if not isinstance(files, list) or not files:
        raise ValueError(
            "Manifest files must be a nonempty list"
        )

    for filename in files:

        relative = safe_path(filename)

        source = INBOX / "files" / relative

        if not source.is_file():
            raise FileNotFoundError(
                f"Missing release file: {filename}"
            )

    return True


def apply_release(manifest):

    changed = []

    for filename in manifest["files"]:

        relative = safe_path(filename)

        source = INBOX / "files" / relative

        destination = ROOT / relative

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            source,
            destination
        )

        changed.append(str(relative))

    return changed


def create_branch(version, run_id):

    safe_version = "".join(
        character
        if character.isalnum()
        or character in ".-_"
        else "-"
        for character in version
    )

    branch = (
        f"oda/release-{safe_version}-{run_id}"
    )

    run([
        "git",
        "switch",
        "-c",
        branch
    ])

    return branch


def commit_release(branch, changed, version):

    run([
        "git",
        "add",
        "--",
        *changed
    ])

    run([
        "git",
        "commit",
        "-m",
        f"ODA release candidate {version}"
    ])

    run([
        "git",
        "push",
        "origin",
        branch
    ])

    return run([
        "git",
        "rev-parse",
        "HEAD"
    ])


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True
    )

    parser.add_argument(
        "--output",
        default="oda_result.json"
    )

    args = parser.parse_args()

    report = {
        "operator_version": "1.0",
        "status": "STARTED",
        "run_id": args.run_id,
    }

    try:

        manifest = load_manifest()

        validate_manifest(manifest)

        version = manifest["version"]

        branch = create_branch(
            version,
            args.run_id
        )

        changed = apply_release(
            manifest
        )

        commit_sha = commit_release(
            branch,
            changed,
            version
        )

        report.update({
            "status": "CANDIDATE_CREATED",
            "version": version,
            "description": manifest["description"],
            "branch": branch,
            "commit_sha": commit_sha,
            "changed_files": changed,
        })

    except Exception as error:

        report.update({
            "status": "FAILED",
            "error": str(error),
        })

    Path(args.output).write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print(json.dumps(report))

    if report["status"] == "FAILED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
