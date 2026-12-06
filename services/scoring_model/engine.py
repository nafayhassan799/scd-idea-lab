"""Load an attested adapter or merged artifact and generate bounded text offline."""

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from jobs.scoring_model.artifacts import base_pin, verify, verify_base
from jobs.scoring_model.manifest import read_manifest
from jobs.scoring_model.prompts import PROMPT_VERSION, PROMPT_VERSIONS, fit_messages


@dataclass(frozen=True)
class Generation:
    text: str
    input_tokens: int
    output_tokens: int


class Generator(Protocol):
    model_id: str

    def generate(self, messages: list[dict[str, str]], timeout: float) -> Generation: ...


def load_adapter_manifest(directory: Path) -> dict:
    manifest = read_manifest(directory)
    pin = base_pin()
    kind = manifest["kind"]
    required = {"adapter_config.json", "adapter_model.safetensors", "tokenizer_config.json", "tokenizer.json"}
    if kind == "qwen-merged":
        required = {"config.json", "tokenizer_config.json", "tokenizer.json"}
        if (directory / "chat_template.jinja").exists():
            required.add("chat_template.jinja")
        if not any(name.endswith(".safetensors") for name in manifest["files"]):
            raise ValueError("Merged artifact has no weights.")
    elif kind not in {"qlora-adapter", "lora-adapter"}:
        raise ValueError("Unrecognized tuned artifact.")
    if (
        manifest["base_revision"] != pin["revision"]
        or manifest["base_sha256"] != pin["files"]["model.safetensors"]
        or manifest["steps_completed"] < 1 or not required <= manifest["files"].keys()
    ):
        raise ValueError("Artifact does not match a completed run against the pinned base.")
    if manifest.get("prompt_version", PROMPT_VERSION) not in PROMPT_VERSIONS:
        raise ValueError("Artifact uses an unsupported prompt version.")
    verify(directory, manifest["files"])
    return manifest


def identity(manifest: dict) -> str:
    if manifest["kind"] == "qwen-merged":
        return "qwen2.5-1.5b-m10-merged-" + manifest["adapter_sha256"][:16]
    return "qwen2.5-1.5b-m10-" + manifest["files"]["adapter_model.safetensors"][:16]


class LocalEngine:
    def __init__(self, model: Any, tokenizer: Any, torch: Any, model_id: str, context: int = 1536,
                 max_new_tokens: int = 160, prompt_version: str = PROMPT_VERSION):
        self.model, self.tokenizer, self.torch = model, tokenizer, torch
        self.model_id = model_id
        self.context = context
        self.max_new_tokens = max_new_tokens
        self.prompt_version = prompt_version

    @classmethod
    def load(cls, artifact: Path, base: Path, device: str = "auto", *, use_base: bool = False,
             context: int = 1536, max_new_tokens: int = 160, cpu_threads: int = 4,
             cpu_dtype: str = "float32") -> "LocalEngine":
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["TOKENIZERS_PARALLELISM"] = "false"
        if not 256 <= context <= 4096 or not 48 <= max_new_tokens <= 256 or not 1 <= cpu_threads <= 8:
            raise ValueError("Inference resource bounds are invalid.")
        import torch  # type: ignore[import-not-found]
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # type: ignore[import-not-found]

        manifest = None if use_base else load_adapter_manifest(artifact)
        is_merged = manifest is not None and manifest["kind"] == "qwen-merged"
        if not is_merged:
            verify_base(base)
        location = artifact if is_merged else base
        device = ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
        if device not in {"cuda", "cpu"} or (device == "cuda" and not torch.cuda.is_available()):
            raise ValueError("Requested inference device is unavailable.")
        if cpu_dtype not in {"float16", "float32"}:
            raise ValueError("CPU dtype must be float16 or float32.")
        dtype = torch.float32 if device == "cpu" and cpu_dtype == "float32" else torch.float16
        options: dict = {}
        if device == "cuda" and not is_merged:
            options["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=torch.float32,
            )
        if device == "cpu":
            torch.set_num_threads(cpu_threads)
        tokenizer = AutoTokenizer.from_pretrained(location, local_files_only=True, trust_remote_code=False)
        device_map = {"": 0 if device == "cuda" else "cpu"}
        model = AutoModelForCausalLM.from_pretrained(
            location, local_files_only=True, trust_remote_code=False, dtype=dtype,
            low_cpu_mem_usage=True, device_map=device_map, use_safetensors=True,
            attn_implementation="sdpa", **options,
        )
        if manifest is not None and not is_merged:
            from peft import PeftModel  # type: ignore[import-not-found]

            model = PeftModel.from_pretrained(
                model, artifact, is_trainable=False, local_files_only=True, device_map=device_map,
            )
        model.eval()
        name = identity(manifest) if manifest else "qwen2.5-1.5b-base-" + base_pin()["revision"][:12]
        return cls(model, tokenizer, torch, name, context, max_new_tokens,
                   manifest.get("prompt_version", PROMPT_VERSION) if manifest else PROMPT_VERSION)

    def generate(self, messages: list[dict[str, str]], timeout: float) -> Generation:
        started = time.monotonic()
        prompt = fit_messages(messages, self.tokenizer, self.context - self.max_new_tokens)
        inputs = self.tokenizer.apply_chat_template(
            prompt, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt",
        ).to(self.model.device)
        used = int(inputs.input_ids.shape[-1])
        if used + self.max_new_tokens > self.context:
            raise ValueError("Tokenizer returned inconsistent prompt lengths.")
        with self.torch.inference_mode():
            output = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, max_time=timeout, do_sample=False,
                temperature=None, top_k=None, top_p=None, use_cache=True, pad_token_id=self.tokenizer.eos_token_id,
            )
        if time.monotonic() - started > timeout:
            raise TimeoutError("Local generation deadline exceeded.")
        tail = output[0][used:]
        return Generation(self.tokenizer.decode(tail, skip_special_tokens=True).strip(), used, len(tail))
