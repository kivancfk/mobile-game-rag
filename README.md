# Harbor Sprouts player support assistant

This project is Homework 02 for the Prompt Engineering course. Harbor Sprouts is an English-language support assistant for a fictional mobile farming game. It answers questions about cloud saves, daily login rewards, and event milestone rewards from a small help center. It can also ask a follow-up when a player's situation is unclear or acknowledge when a policy, account lookup, or action is unavailable.

## Run the assistant

Use Python 3.9 or newer and Ollama running locally on port 11434. The application uses the Python standard library. If the model is missing, download it with `ollama pull qwen2.5:1.5b-instruct`.

From this directory, run the assistant:

```sh
python3 support.py --show-retrieval "My farm is linked on Android. How do I bring it over to my iPad?"
```

The default prompt is the engineered variant. Add `--variant baseline` to try the baseline, or `--model qwen2.5:7b-instruct` to use the model from the follow-up experiment. Install it with `ollama pull qwen2.5:7b-instruct` if needed. Each command handles one question. When the assistant asks a follow-up, include the original situation and your new detail in the next command.

## How it works

1. [Help articles](help-center/) contain ten sections with stable IDs. The retriever ranks sections by term overlap, boosts repeated and rarer terms, and gives title terms extra weight. It sends up to four matching sections to the model.
2. [Prompt designs](prompts/) define two variants. The baseline asks the model to answer from the excerpts and cite them. The engineered prompt adds decision rules and examples for when to resolve a case, ask a focused question, or say the answer is unavailable. Both prompts use the same output fields.
3. [The application](support.py) sends the retrieved excerpts and question to Ollama for a structured reply. It checks the reply shape and verifies that citation IDs belong to the retrieved excerpts. Citation relevance is assessed during evaluation.

## Reproduce the evaluation

```sh
python3 evaluate.py run --dataset development --output /tmp/harbor-dev.jsonl
python3 evaluate.py run --dataset holdout --output /tmp/harbor-holdout.jsonl
python3 evaluate.py run --dataset holdout --model qwen2.5:7b-instruct --output /tmp/harbor-7b-holdout.jsonl
python3 evaluate.py score --results evaluation/holdout-run.jsonl --grades evaluation/holdout-grades.json
python3 evaluate.py score --results evaluation/holdout-7b-run.jsonl --grades evaluation/holdout-7b-grades.json
```

The run command creates a new file. The score command checks that the manual grades match the recorded run. To grade a fresh run, review its responses against the expected behavior in [the test cases](evaluation/holdout.json), record `"pass"` or a specific reason for each response in the same format as the included grades, and set `results_sha256` to the SHA-256 fingerprint of that run.

The 7B model raised the baseline from **3/24 to 10/24** and the engineered prompt from **4/24 to 14/24** on the same 24 cases. Both remained below the agreed targets. See the [evaluation report](evaluation/report.md) and [sample inputs and outputs](evaluation/examples.txt).
