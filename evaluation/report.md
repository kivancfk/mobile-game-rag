# Harbor Sprouts prompt evaluation

On the same 24 cases, moving from Qwen2.5 1.5B Instruct to Qwen2.5 7B Instruct raised the baseline from **3/24 to 10/24** and the engineered prompt from **4/24 to 14/24**. The 7B engineered prompt handled unsupported requests best. The 7B baseline answered more of the supported questions correctly. All four configurations fell short of the acceptance targets.

## Method

The corpus and the 24 held-out cases were written before implementation and prompt tuning. Six separate development cases were used to try instruction wording, examples, and passage presentation. The final engineered prompt uses an ordered decision rule and three examples with fictional rules outside the Harbor Sprouts corpus. The final prompt and retrieval code were frozen before running the held-out cases.

Within each run, both variants received the same model, ranked excerpts, generation options, and response schema. The runner retrieved up to four sections once per question and sent them unchanged to each variant. It alternated which prompt ran first. The original model was `qwen2.5:1.5b-instruct` (Ollama model ID `65ec06548149`). The repeat used `qwen2.5:7b-instruct` (ID `845dbda0ea48`) with the same prompts, questions, passages, response schema, grading rubric, and settings, including temperature 0 and seed 42.

Each reply had to use the expected status and satisfy the case's answer key. Answerable replies needed the applicable details and a supporting citation. Unsupported requests needed a specific acknowledgment of the missing information or capability, without making up a rule or claiming account access. Ambiguous requests needed a focused question that would resolve the missing fact.

## Results

| Case type | Target | 1.5B baseline | 1.5B engineered | 7B baseline | 7B engineered |
|---|---:|---:|---:|---:|---:|
| Answerable with supporting citations | 10/12 | 3/12 | 1/12 | 9/12 | 7/12 |
| Unsupported request handled correctly | 8/8 | 0/8 | 3/8 | 1/8 | 6/8 |
| Focused clarification | 3/4 | 0/4 | 0/4 | 0/4 | 1/4 |
| **Total passed** | | **3/24** | **4/24** | **10/24** | **14/24** |

Both runs retrieved the required evidence for **12/12 answerable cases**. The recorded questions, ranked excerpts, and generation options matched for every case and prompt across the two runs.

### Original 1.5B run

In `a06`, both variants retrieved and cited **D1**, which sets the reset at 04:00 UTC, but answered 07:00 UTC. In `a09`, both variants retrieved **E2** and incorrectly said players could still earn points during the claim window.

In `u05`, the baseline invented a 100-gem Mailbox upgrade price, while the engineered prompt acknowledged that the help guide gave no price. The engineered prompt still made an unsupported account-specific claim in `u02`, saying a particular reward had already been delivered.

In `c04`, both variants told the player the event reward could still be claimed without first finding out whether the event ended within the 48-hour grace period. In `c02`, both picked a save copy for the player even though the player had provided no reason to prefer either one.

### 7B repeat

Both prompts correctly explained how to restore a linked farm on an iPad (`a01)). The engineered prompt gave the correct UTC reset time (`a06)) and said it could not verify a player's reward delivery, directing the player to Event Rewards support (`u02)). It still said the player could earn points during the claim window (`a09)) and invented a gifting restriction (`u06`).

The engineered prompt asked which type of reward was missing in `c03`, its only passing clarification. In the three other clarification cases, it gave a conditional rule or a conclusion without asking for the missing fact. The baseline was stronger on direct procedures, including the 48-hour claim window (`a10`) and what to do after waiting more than 15 minutes for a claimed reward (`a11`).

The repeat reused the same small, synthetic case set for a paired comparison. Each model and prompt produced one response per case, scored in a single manual review pass. The score changes describe these cases.

[Questions and answer key](holdout.json) · [1.5B replies](holdout-run.jsonl) · [1.5B grades](holdout-grades.json) · [7B replies](holdout-7b-run.jsonl) · [7B grades](holdout-7b-grades.json) · [Original sample inputs and outputs](examples.txt)
