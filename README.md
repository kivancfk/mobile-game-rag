# Harbor Sprouts player support assistant

This project is Homework 02 for the Prompt Engineering course. Harbor Sprouts is an English-language support assistant for a fictional mobile farming game. It answers questions about cloud saves, daily login rewards, and event milestone rewards from a small help center. It can also ask a follow-up when a player's situation is unclear or acknowledge when a policy, account lookup, or action is unavailable.

## Run the assistant

Use Python 3.9 or newer and Ollama running locally on port 11434. The application uses the Python standard library. Install the default model with `ollama pull qwen2.5:7b-instruct`.

From this directory, run the assistant:

```sh
python3 support.py
python3 support.py --show-retrieval "My farm is linked on Android. How do I bring it over to my iPad?"
```

Launch without a question to chat. When the assistant asks a follow-up, reply with the missing detail. Type `/reset` to start a new topic or `/quit` to exit. Passing a question runs the one-shot mode. Add `--variant baseline` to try the baseline, `--model-only` to run the engineered prompt without the event timing rules, or `--model qwen2.5:1.5b-instruct` to use the smaller model.

## How it works

1. [Help articles](help-center/) contain ten sections with stable IDs. The app sends all ten by default. With `--context lexical`, the original retriever ranks up to four sections by weighted term overlap and uses the current and recent player messages as the query.
2. [Prompt designs](prompts/) define two variants. The baseline asks the model to answer from the excerpts and cite them. The engineered prompt adds decision rules and examples for when to resolve a case, ask a focused question, or say the answer is unavailable. Both prompts use the same output fields.
3. [Event timing rules](event_timing.py) distinguish claim windows from delivery waits using the supplied help sections. Applying a deadline to a player's case requires an explicit elapsed time. Questions outside those rules go to Ollama with the selected excerpts, current question, and up to three recent exchanges.
4. [The application](support.py) checks the model reply shape and verifies that citation IDs belong to the supplied excerpts. A truncated reply that fails validation gets one retry with a higher output limit. If the model still cannot provide a valid reply, the app shows a short fallback message.

## Reproduce the evaluation

```sh
python3 -m unittest discover -s tests
python3 evaluate.py run --dataset development --output /tmp/harbor-dev.jsonl
python3 evaluate.py run --dataset holdout --output /tmp/harbor-revision-original.jsonl
python3 evaluate.py run --dataset revision-holdout --output /tmp/harbor-revision-fresh.jsonl
python3 evaluate.py score --results evaluation/revision-original-run.jsonl --grades evaluation/revision-original-grades.json
python3 evaluate.py score --dataset revision-holdout --results evaluation/revision-fresh-run.jsonl --grades evaluation/revision-fresh-grades.json
python3 evaluate.py run --dataset accuracy-holdout --compare-event-timing --output /tmp/harbor-timing-eval.jsonl
python3 evaluate.py score --dataset accuracy-holdout --results evaluation/event-timing-comparison/accuracy-holdout.jsonl --grades evaluation/event-timing-comparison/accuracy-holdout-grades.json
```

The run command creates a new file. The score command checks that the manual grades match the recorded run. To grade a fresh run, review its replies against the [original cases](evaluation/holdout.json) or [fresh cases](evaluation/revision-holdout.json). Record `"pass"` or a specific reason for each case and prompt, and set `results_sha256` to the SHA-256 fingerprint of that run. A conversation passes when both turns meet the expected behavior.

The revision scored **11/24** for the baseline and **10/24** for the engineered prompt on the original cases, and **6/18** and **8/18** on the fresh set. The engineered prompt improved on the original clarification questions but regressed on answerable questions compared with the earlier 7B run. See the [evaluation report](evaluation/report.md) and [sample inputs and outputs](evaluation/examples.txt).

The event timing rules raised the engineered workflow from **10/24 to 12/24** on the original set and from **8/18 to 10/18** on the earlier 18-case set, while retaining every previously passing case. The new 14-case set also tests misleading policy claims and nonexistent source IDs. Its total rose from **5/14 to 6/14**, with direct answers at **3/6** in both runs. See the [event timing comparison](evaluation/report.md#event-timing-and-policy-checks).
