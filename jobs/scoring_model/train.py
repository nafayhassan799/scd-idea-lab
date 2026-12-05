"""Train a QLoRA instruction adapter on the pinned 1.5B Qwen base."""

import argparse
import json
import os
import random
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from jobs.scoring_model.artifacts import files, sha256, verify_base, write_json
from jobs.scoring_model.dataset import Example, load
from jobs.scoring_model.prompts import PROMPT_VERSION, messages, rubrics, target_text


def check_split(data: Path, name: str) -> list[Example]:
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    path = data / f"{name}.jsonl"
    if manifest["splits"][path.name]["sha256"] != sha256(path):
        raise ValueError(f"Dataset hash mismatch for {name}.")
    rows = load(path)
    if any(item.split != name for item in rows):
        raise ValueError("Dataset file contains a foreign split.")
    return rows


def tokenize(tokenizer: Any, row: Example, specs: dict, maximum: int) -> tuple[list[int], int]:
    prefix = tokenizer.apply_chat_template(
        messages(row.task, specs[row.task.dimension]), tokenize=True, add_generation_prompt=True,
    )
    completion = tokenizer.encode(target_text(row.target), add_special_tokens=False)
    completion.append(tokenizer.eos_token_id)
    if len(prefix) + len(completion) > maximum:
        raise ValueError(f"{row.example_id} exceeds context limit {maximum}; preserve all admitted evidence.")
    return prefix + completion, len(completion)


def batches(tokenizer: Any, rows: Iterable[Example], specs: dict, maximum: int) -> list[tuple[list[int], int]]:
    return [tokenize(tokenizer, row, specs, maximum) for row in rows]


def prepare(args: argparse.Namespace, torch: Any):
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training  # type: ignore[import-not-found]
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # type: ignore[import-not-found]

    pin = verify_base(args.base)
    gpu = args.device == "cuda"
    compute_type = torch.float16 if args.compute == "float16" else torch.float32
    quantization = (BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=compute_type,
    ) if gpu else None)
    tokenizer = AutoTokenizer.from_pretrained(args.base, local_files_only=True, trust_remote_code=False)
    if tokenizer.eos_token_id is None:
        raise ValueError("Pinned tokenizer has no EOS token.")
    model = AutoModelForCausalLM.from_pretrained(
        args.base, dtype=torch.float16, quantization_config=quantization, local_files_only=True,
        trust_remote_code=False, device_map={"": 0 if gpu else "cpu"}, low_cpu_mem_usage=True,
        attn_implementation="sdpa",
    )
    model.config.use_cache = False
    if gpu:
        prepare_model_for_kbit_training(
            model, use_gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
        )
        # The tied frozen embedding is otherwise promoted to float32 by PEFT.
        frozen = model.get_input_embeddings().weight
        frozen.data = frozen.data.to(torch.float16)
        output = model.get_output_embeddings().weight
        if output is not frozen:
            output.data = output.data.to(torch.float16)
    targets = ["q_proj", "v_proj"]
    last_layer = model.config.num_hidden_layers - 1
    scope = {} if gpu else {"layers_to_transform": [last_layer], "layers_pattern": "layers"}
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.0, target_modules=targets,
        bias="none", task_type="CAUSAL_LM", **scope,
    ))
    if gpu and not getattr(model, "is_loaded_in_4bit", False):
        raise RuntimeError("The base is not loaded as a 4-bit model.")
    return model, tokenizer, pin, targets


def loss_for(torch: Any, model: Any, batch: tuple[list[int], int]) -> Any:
    tokens, length = batch
    input_ids = torch.tensor([tokens], device=model.get_input_embeddings().weight.device)
    # Only completion positions contribute to cross entropy, including the first output
    # predicted from the final prompt token. This also avoids allocating prompt-only logits.
    outputs = model(input_ids=input_ids, use_cache=False, logits_to_keep=length + 1)
    return torch.nn.functional.cross_entropy(
        outputs.logits[:, :-1, :].reshape(-1, outputs.logits.shape[-1]).float(),
        input_ids[:, -length:].reshape(-1),
    )


def evaluate(torch: Any, model: Any, held: list[tuple[list[int], int]]) -> float:
    model.eval()
    with torch.inference_mode():
        result = sum(float(loss_for(torch, model, item).item()) for item in held) / len(held)
    model.train()
    return result


def train(args: argparse.Namespace) -> dict:
    import psutil  # type: ignore[import-untyped]
    import torch  # type: ignore[import-not-found]

    gpu = args.device == "cuda"
    if gpu and not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this QLoRA job. Use a supported GPU or the notebook.")
    if args.output.exists() and any(args.output.iterdir()):
        raise ValueError("Choose a fresh adapter output directory.")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if gpu:
        torch.cuda.manual_seed_all(args.seed)
        torch.cuda.reset_peak_memory_stats()
    else:
        torch.set_num_threads(4)
    start = time.perf_counter()
    model, tokenizer, pin, targets = prepare(args, torch)
    specs = rubrics()
    training = batches(tokenizer, check_split(args.dataset, "train"), specs, args.context)
    validation = batches(tokenizer, check_split(args.dataset, "validation"), specs, args.context)
    sample = validation[:args.validation_examples]
    if not sample:
        raise ValueError("The validation set is empty.")
    args.output.mkdir(parents=True, exist_ok=True)
    parameters = [param for param in model.parameters() if param.requires_grad]
    trainable = sum(param.numel() for param in parameters)
    initial_loss = evaluate(torch, model, sample)
    print(json.dumps({"event": "preflight", "validation_loss": initial_loss, "trainable": trainable,
                      "max_tokens": max(len(row[0]) for row in training + validation),
                      "gpu": torch.cuda.get_device_name() if gpu else None,
                      "seconds": time.perf_counter() - start}), flush=True)
    optimizer = torch.optim.AdamW(parameters, lr=args.learning_rate)
    step = 0
    step_losses: list[float] = []
    examples_seen = 0
    process = psutil.Process()
    rss_peak = process.memory_info().rss
    with (args.output / "training.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for _epoch in range(args.epochs):
            order = list(training)
            random.shuffle(order)
            for offset in range(0, len(order), args.accumulation):
                group = order[offset:offset + args.accumulation]
                optimizer.zero_grad(set_to_none=True)
                losses = []
                for batch in group:
                    loss = loss_for(torch, model, batch)
                    if not bool(torch.isfinite(loss).item()):
                        raise ValueError("Nonfinite loss during training.")
                    (loss / len(group)).backward()
                    losses.append(float(loss.detach().item()))
                norm = torch.nn.utils.clip_grad_norm_(parameters, 1.0, error_if_nonfinite=True)
                optimizer.step()
                step += 1
                examples_seen += len(losses)
                rss_peak = max(rss_peak, process.memory_info().rss)
                step_losses.append(sum(losses) / len(losses))
                point = {"step": step, "loss": step_losses[-1], "gradient_norm": float(norm.item()),
                         "elapsed_seconds": round(time.perf_counter() - start, 2),
                         "allocated_cuda_bytes": torch.cuda.memory_allocated() if gpu else None}
                stream.write(json.dumps(point) + "\n")
                stream.flush()
                print(json.dumps(point), flush=True)
                if args.max_steps and step >= args.max_steps:
                    break
            if args.max_steps and step >= args.max_steps:
                break
    if not step_losses:
        raise ValueError("No training steps ran.")
    final_loss = evaluate(torch, model, sample)
    model.save_pretrained(args.output, safe_serialization=True)
    tokenizer.save_pretrained(args.output)
    manifest = {
        "schema_version": "1", "kind": "qlora-adapter" if gpu else "lora-adapter", "base_repository": pin["repository"],
        "base_revision": pin["revision"], "base_sha256": pin["files"]["model.safetensors"],
        "base_reported_parameters": pin["reported_parameters"], "dataset_sha256": sha256(args.dataset / "manifest.json"),
        "dataset_version": "m10-candidates-v1", "prompt_version": PROMPT_VERSION,
        "seed": args.seed, "quantization": "NF4, double quantization, " + args.compute if gpu else "frozen float16 base",
        "adapter_layers": "all attention blocks" if gpu else "last attention block",
        "rank": args.rank, "alpha": args.rank * 2, "target_modules": targets,
        "optimizer": "AdamW", "learning_rate": args.learning_rate, "batch_size": 1,
        "gradient_accumulation": args.accumulation, "epochs_requested": args.epochs, "steps_completed": step,
        "context": args.context, "training_examples_seen": examples_seen, "trainable_parameters": trainable,
        "train_loss_mean": round(sum(step_losses) / step, 5),
        "train_loss_first": round(step_losses[0], 5), "train_loss_last": round(step_losses[-1], 5),
        "validation_examples": len(sample), "validation_loss_before": round(initial_loss, 5),
        "validation_loss_after": round(final_loss, 5), "elapsed_seconds": round(time.perf_counter() - start, 2),
        "gpu": torch.cuda.get_device_name() if gpu else None, "torch": torch.__version__, "cuda": torch.version.cuda,
        "gpu_peak_allocated_bytes": torch.cuda.max_memory_allocated() if gpu else None,
        "gpu_peak_reserved_bytes": torch.cuda.max_memory_reserved() if gpu else None,
        "process_peak_sampled_rss_bytes": rss_peak,
        "files": files(args.output, (".json", ".jsonl", ".safetensors", ".txt")),
    }
    write_json(args.output / "m10-manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path(".idea-lab-data/m10/base"))
    parser.add_argument("--dataset", type=Path, default=Path("data/m10/v1"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261205)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--max-steps", type=int, default=0)
    parser.add_argument("--accumulation", type=int, default=4)
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--context", type=int, default=1024)
    parser.add_argument("--learning-rate", type=float, default=0.0002)
    parser.add_argument("--validation-examples", type=int, default=12)
    parser.add_argument("--compute", choices=("float16", "float32"), default="float32")
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    args = parser.parse_args()
    if min(args.epochs, args.accumulation, args.rank, args.context, args.validation_examples) < 1 or args.max_steps < 0:
        parser.error("Epochs, batch settings, context, and validation count must be positive.")
    print(json.dumps(train(args), indent=2))


if __name__ == "__main__":
    main()
