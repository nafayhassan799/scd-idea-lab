"""Exercise the container's actual tokenizer, Qwen generation and adapter reload offline."""

from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace
from transformers import PreTrainedTokenizerFast, Qwen2Config, Qwen2ForCausalLM

from jobs.scoring_model.prompts import fit_messages
from services.scoring_model.engine import LocalEngine


def main() -> None:
    raw = Tokenizer(WordLevel({"[UNK]": 0, "[EOS]": 1, "score": 2, "evidence": 3}, unk_token="[UNK]"))
    raw.pre_tokenizer = Whitespace()
    tokenizer = PreTrainedTokenizerFast(
        tokenizer_object=raw, unk_token="[UNK]", eos_token="[EOS]", pad_token="[EOS]",
        chat_template="{% for message in messages %}{{ message['content'] }} {% endfor %}",
    )
    prompt = [{"role": "user", "content": "score evidence"}]
    assert fit_messages(prompt, tokenizer, 2) == prompt
    config = Qwen2Config(
        vocab_size=4, hidden_size=16, intermediate_size=32, num_hidden_layers=1,
        num_attention_heads=2, num_key_value_heads=1, pad_token_id=1, bos_token_id=1, eos_token_id=1,
    )
    model = get_peft_model(Qwen2ForCausalLM(config), LoraConfig(r=2, target_modules=["q_proj"], task_type="CAUSAL_LM"))
    with TemporaryDirectory() as folder:
        artifact = Path(folder)
        model.save_pretrained(artifact, safe_serialization=True)
        reloaded = PeftModel.from_pretrained(Qwen2ForCausalLM(config), artifact, local_files_only=True).eval()
        engine = LocalEngine(reloaded, tokenizer, torch, "smoke-qlora", context=32, max_new_tokens=2)
        result = engine.generate(prompt, timeout=10)
    assert result.input_tokens == 2 and 1 <= result.output_tokens <= 2


if __name__ == "__main__":
    main()
