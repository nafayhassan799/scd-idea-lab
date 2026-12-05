# M10t training and artifacts

The authoritative guide calls for an open 1B–3B model, LoRA or QLoRA, a merged serving artifact, and reproducible evaluation. This phase uses Qwen2.5-1.5B-Instruct. The checkpoint and tokenizer are Apache-2.0. Its official card reports 1.54B parameters, 32,768-token context, and instruction tuning for structured outputs. SmolLM2-1.7B-Instruct is an Apache-2.0 alternative with an 8,192-token configuration. Qwen's smaller parameter count and documented JSON behavior make it a practical first choice. The published Qwen revision and every selected file checksum are in [base-model.json](../data/m10/base-model.json). The base weights file is 3,087,467,144 bytes. [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) · [SmolLM2 model card](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct) · [SmolLM2 config](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct/blob/main/config.json)

The local laptop reports an Intel i7-8850H with 6 cores/12 threads, 15.81 GiB visible RAM, and a Quadro P2000 with 4,096 MiB VRAM, CUDA capability 6.1, NVIDIA driver 573.71 and advertised CUDA support 12.8. At initial capture, 1.76 GiB RAM was available, and C: and D: had 16.86 and 11.19 GiB free. Docker Desktop was Linux amd64 28.3.2 on WSL 2 with an approximately 7.66 GiB VM memory limit. The earlier local Python environment had only the MiniLM model files and lacked PyTorch, Transformers, PEFT and bitsandbytes. PyTorch's CUDA 11.8 wheel and bitsandbytes' Pascal-capable NF4 code are the local candidate. The isolated environment avoids altering the repo's usual Python dependencies. [bitsandbytes hardware matrix](https://huggingface.co/docs/bitsandbytes/installation) · [PyTorch wheel matrix](https://pytorch.org/get-started/previous-versions/)

## Native or notebook run

The reproducible default is batch size 1, gradient accumulation 4, one requested epoch, rank 8, alpha 16, dropout 0, `q_proj` and `v_proj` targets, AdamW at 0.0002, seed 20261205, cap 1,024 tokens and NF4 double quantization. The local default uses float32 quantized matmul on Pascal. The notebook uses float16 on the free GPU when available. The GPU job applies the verified base chat template and trains on completion logits only. Long examples are rejected with their ID if the admitted evidence would exceed the limit. The manifest captures actual settings and performed steps, loss, memory, duration and checksums.

```powershell
python -m venv .idea-lab-data/p5-venv
$scdModelPy = '.idea-lab-data/p5-venv/Scripts/python.exe'
& $scdModelPy -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu118
& $scdModelPy -m pip install -r jobs/scoring_model/requirements-ml.txt
& $scdModelPy -m jobs.scoring_model.fetch
& $scdModelPy -m jobs.scoring_model.dataset
& $scdModelPy -m jobs.scoring_model.train --output .idea-lab-data/m10/adapter
& $scdModelPy -m jobs.scoring_model.evaluate --output .idea-lab-data/m10/eval
& $scdModelPy -m jobs.scoring_model.merge --base .idea-lab-data/m10/base --adapter .idea-lab-data/m10/adapter --output .idea-lab-data/m10/merged
```

Open [the reproducible notebook](../notebooks/m10-qlora.ipynb) in Colab if the local GPU is unsuitable. Select a free GPU runtime and run all cells. The first code cell checks CUDA and stops before downloading if no GPU is assigned. It uses the notebook runtime's GPU PyTorch and records its version. Download the adapter and evaluation ZIP when it finishes, then place the `adapter` and `eval` folders under `.idea-lab-data/m10`. The notebook can retain the large merged weights in the transient runtime while the small adapter is transferred. Reproduce the merge locally with the command above if the notebook artifact is unavailable. Cloud quota and availability require the student's own session.

The intended local artifact paths are `.idea-lab-data/m10/base`, `adapter` and `merged` under that root. A completed run writes `m10-manifest.json` and `training.jsonl`. Merge reloads the verified adapter, performs a safe PEFT merge into half-precision weights, retains the base license, and verifies the resulting files. Keep weights outside ordinary Git and publish a release or model registry artifact only after verifying the manifest, license and applicable permission. The model container mounts verified files and starts offline. Check [evaluation](model-evaluation.md) for actual run status and [M10 serving](scoring-model-api.md) for deployment.

## Local QLoRA pilot

On 2026-12-05, CUDA 11.8 and PyTorch `2.7.1+cu118` ran on the Quadro P2000. The first launch exposed a dtype mismatch between the final Qwen normalization and the tied output head. The corrected job kept the frozen model weights in their loaded precision, checkpointed activations, and completed 16 AdamW updates on 32 of 300 training candidates in 207.22 seconds. It trained 1,089,536 parameters and used up to 785 tokens in the encoded data. The remaining settings match the default except accumulation 2 and validation on the same eight examples before and after the update.

```powershell
& $scdModelPy -m jobs.scoring_model.train --output .idea-lab-data/m10/adapter --max-steps 16 --accumulation 2 --validation-examples 8
```

The first, final and mean step training losses were 1.39130, 0.78658 and 0.97354. Validation loss moved from 1.20601 to 0.67719. CUDA peak allocated memory was 1.32 GiB and peak reserved memory was 1.36 GiB. Sampled process RSS peaked at 416 MiB. The 4,372,840-byte adapter is stored in `.idea-lab-data/m10/adapter/adapter_model.safetensors`. Its SHA-256 is `e33dda021dc069ec499c8086c877aa78f3ea082dfe0c7ce5eb4d70a198781410`. The pilot used unreviewed synthetic candidates. Use the full-epoch command after student contributions and rubric adjudication.

The pilot reloaded for GPU generation. PEFT merged it into two verified float16 SafeTensors shards totaling 3,087,466,592 bytes in `.idea-lab-data/m10/merged`. The serving ID is `qwen2.5-1.5b-m10-merged-e33dda021dc069ec`. [Adapter manifest](../data/m10/runs/p2000-pilot/adapter-manifest.json) · [Loss trace](../data/m10/runs/p2000-pilot/training.jsonl) · [Merged manifest and checksums](../data/m10/runs/p2000-pilot/merged-manifest.json)

### Extended preliminary run

The same seed, model, data and settings completed 56 updates on 112 candidate examples in 482.36 seconds. Mean training loss was 0.75537 and the final step was 0.40656. Loss on the same eight validation examples moved from 1.20601 to 0.42364. The GPU peak remained 1.32 GiB allocated and 1.36 GiB reserved. Sampled process RSS peaked at 387.68 MiB. The adapter is `.idea-lab-data/m10/adapter-56` and its weights have SHA-256 `20e456c73682032263384476e73f0b356145490648fb46d2e438acca9f64c0ab`. The two runs are separate checkpoints from the same base.

```powershell
& $scdModelPy -m jobs.scoring_model.train --output .idea-lab-data/m10/adapter-56 --max-steps 56 --accumulation 2 --validation-examples 8
& $scdModelPy -m jobs.scoring_model.evaluate --models tuned --compact --device cuda --adapter .idea-lab-data/m10/adapter-56 --output .idea-lab-data/m10/eval-56 --timeout 45 --output-tokens 112
& $scdModelPy -m jobs.scoring_model.merge --base .idea-lab-data/m10/base --adapter .idea-lab-data/m10/adapter-56 --output .idea-lab-data/m10/merged-56
```

The extended merge completed and both weight shards were verified in `.idea-lab-data/m10/merged-56`. Its expected identity is `qwen2.5-1.5b-m10-merged-20e456c736820322`. [Extended adapter manifest](../data/m10/runs/p2000-56/adapter-manifest.json) · [Loss trace](../data/m10/runs/p2000-56/training.jsonl) · [Merged manifest and checksums](../data/m10/runs/p2000-56/merged-manifest.json)
