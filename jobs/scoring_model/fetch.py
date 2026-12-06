"""Download the pinned training base explicitly and verify each file."""

import argparse
from pathlib import Path

from jobs.scoring_model.artifacts import base_pin, verify_base


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".idea-lab-data/m10/base"))
    args = parser.parse_args()
    from huggingface_hub import snapshot_download  # type: ignore[import-not-found]

    pin = base_pin()
    snapshot_download(repo_id=pin["repository"], revision=pin["revision"], local_dir=args.output,
                      allow_patterns=list(pin["files"]), max_workers=4)
    verify_base(args.output)
    print(f"Verified {pin['repository']}@{pin['revision']}")


if __name__ == "__main__":
    main()
