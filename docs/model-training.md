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
