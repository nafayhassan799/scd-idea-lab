"""Merge a validated QLoRA adapter into a licensed local base for serving."""

import argparse
import shutil
from pathlib import Path

from jobs.scoring_model.artifacts import files, sha256, verify_base, write_json
from services.scoring_model.engine import load_adapter_manifest


def merge(base: Path, adapter: Path, output: Path) -> None:
    import torch  # type: ignore[import-not-found]
    from peft import PeftModel  # type: ignore[import-not-found]
    from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore[import-not-found]

    if output.exists() and any(output.iterdir()):
        raise ValueError("Choose an empty merge output directory.")
    verify_base(base)
    manifest = load_adapter_manifest(adapter)
    if manifest["kind"] not in {"qlora-adapter", "lora-adapter"}:
        raise ValueError("Only a trained adapter can be merged.")
    torch.set_num_threads(4)
    base_model = AutoModelForCausalLM.from_pretrained(
        base, local_files_only=True, trust_remote_code=False, dtype=torch.float16, low_cpu_mem_usage=True,
        device_map={"": "cpu"}, use_safetensors=True,
    )
    wrapped = PeftModel.from_pretrained(
        base_model, adapter, is_trainable=False, local_files_only=True, device_map={"": "cpu"},
    )
    merged = wrapped.merge_and_unload(safe_merge=True)
    merged.config.use_cache = True
    output.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(output, safe_serialization=True, max_shard_size="2GB")
    AutoTokenizer.from_pretrained(base, local_files_only=True).save_pretrained(output)
    shutil.copyfile(base / "LICENSE", output / "LICENSE")
    merged_manifest = {
        **manifest, "kind": "qwen-merged", "dtype": "float16",
        "adapter_sha256": manifest["files"]["adapter_model.safetensors"],
        "files": {**files(output, (".jinja", ".json", ".safetensors", ".txt")), "LICENSE": sha256(output / "LICENSE")},
    }
    write_json(output / "m10-manifest.json", merged_manifest)
    load_adapter_manifest(output)
    print("Merged weight checksums verified.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    merge(args.base, args.adapter, args.output)


if __name__ == "__main__":
    main()
