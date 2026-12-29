"""Run once in the isolated Mac environment with the verified compatibility tokenizer."""

import hashlib
import json
from pathlib import Path

from transformers import AutoTokenizer

from experiments.omlx.window import prompt


def main() -> None:
    (model,) = Path("models").iterdir()
    tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True, trust_remote_code=False)
    cases = {}
    for size in (256, 4096, 32768, 131072, 262016):
        for i in range(5 if size in (4096, 32768) else 1):
            for warm in [False, True] if size in (4096, 32768) else [False]:
                text = prompt(size, i, warm)
                rendered = tokenizer.apply_chat_template(
                    [{"role": "user", "content": text}],
                    add_generation_prompt=True,
                    enable_thinking=False,
                    tokenize=False,
                )
                ids = tokenizer.encode(rendered, add_special_tokens=False)
                cases[hashlib.sha256(text.encode()).hexdigest()] = {
                    "count": len(ids),
                    "ids": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                }
    with Path("manifest.json").open("x") as f:
        json.dump(cases, f, sort_keys=True, indent=2)


if __name__ == "__main__":
    main()
