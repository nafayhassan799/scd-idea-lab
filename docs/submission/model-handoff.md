# Model artifact handoff

Selected 4-bit QLoRA adapter: `.idea-lab-data/m10/adapter-numeric-v2/step-75`, identity `qwen2.5-1.5b-m10-63f44df27a93e5dc`, `adapter_model.safetensors` SHA-256 `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`. The selected merged float16 artifact is `.idea-lab-data/m10/merged-numeric-v2`. See `data/m10/runs/p2000-numeric-v2/midpoint-manifest.json`, `merged-manifest.json`, `docs/model-training.md` and the original base-model license before copying. Paths are local, not a claim that markers can access them.

Before release: verify every manifest checksum against the existing files; verify the license and recipient access; select a permitted model registry or release asset with sufficient space; publish only with the appropriate authorization; record the immutable URL/digest and test access from the documented serving setup. Do not commit weights, duplicate them locally, retrain, or infer permission to publish them. The existing adapter and model assets must be preserved.

On 2026-12-06, the existing adapter weights in the primary `scd-idea-lab` workspace were read and SHA-256 verified against the selected manifest; the digest matched `63f44df27a93e5dcb1f4bae21ebf1f9f2a67fb361fbeced83db65ecd7dcf5c21`. This confirms the local adapter file only, not remote publication or the merged artifact shards.

A private ZIP of the full selected checkpoint, including adapter configuration, tokenizer files and `m10-manifest.json`, was created and verified. Its ZIP SHA-256 is `27a846995eeffaf6bda20504fa6a5221d2ff9df57d764c7823c9853238045c92`. The teammate reported verifying the package. This private exchange does not establish that graders can access a durable release or registry, and no public publication is implied.
