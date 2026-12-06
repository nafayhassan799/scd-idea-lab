"""Offline MiniLM embeddings with attention-mask pooling and L2 normalization."""

import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped]
from tokenizers import Tokenizer  # type: ignore[import-untyped]

from services.kb.model_files import (
    MODEL,
    REVISION,
    TOKENIZER_BLOB,
    artifact_variant,
    valid_artifact,
)

DIMENSIONS = 384
BATCH_SIZE = 32


class MiniLM:
    def __init__(self, path: Path | None = None):
        root = path or Path(os.getenv("KB_MODEL_DIR", ".idea-lab-data/model"))
        variant, digest = artifact_variant()
        tokenizer_file, model_file = root / "tokenizer.json", root / variant
        if not valid_artifact(tokenizer_file, TOKENIZER_BLOB, True) or not valid_artifact(model_file, digest):
            raise ValueError("Prepare and verify the pinned embedding model before startup.")
        self.version = f"{MODEL}@{REVISION}:{variant}:masked-mean-l2-v1"
        self.tokenizer = Tokenizer.from_file(str(tokenizer_file))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_file), sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {value.name for value in self.session.get_inputs()}

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            tokens = self.tokenizer.encode_batch(list(texts[start:start+BATCH_SIZE]))
            mask = np.asarray([token.attention_mask for token in tokens], dtype=np.int64)
            batch = {
                "input_ids": np.asarray([token.ids for token in tokens], dtype=np.int64),
                "token_type_ids": np.asarray([token.type_ids for token in tokens], dtype=np.int64),
                "attention_mask": mask,
            }
            hidden = self.session.run(["last_hidden_state"], {key: batch[key] for key in self.inputs})[0]
            if hidden.shape[-1] != DIMENSIONS:
                raise ValueError("The model output has an unexpected embedding dimension.")
            weights = mask[:, :, None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1)
            norm = np.linalg.norm(pooled, axis=1, keepdims=True)
            vectors.extend((pooled / norm.clip(min=1e-12)).tolist())
        return vectors
