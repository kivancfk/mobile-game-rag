# Harbor Sprouts prompt evaluation

## Initial experiments

On the same 24 cases, moving from Qwen2.5 1.5B Instruct to Qwen2.5 7B Instruct raised the baseline from **3/24 to 10/24** and the engineered prompt from **4/24 to 14/24**. The 7B engineered prompt handled unsupported requests best. The 7B baseline answered more of the supported questions correctly. All four configurations fell short of the acceptance targets.

### Method

The corpus and the 24 held-out cases were written before implementation and prompt tuning. Six separate development cases were used to try instruction wording, examples, and passage presentation. The final engineered prompt uses an ordered decision rule and three examples with fictional rules outside the Harbor Sprouts corpus. The final prompt and retrieval code were frozen before running the held-out cases.

Within each run, both variants received the same model, ranked excerpts, generation options, and response schema. The runner retrieved up to four sections once per question and sent them unchanged to each variant. It alternated which prompt ran first. The original model was `qwen2.5:1.5b-instruct` (Ollama model ID `65ec06548149`). The repeat used `qwen2.5:7b-instruct` (ID `845dbda0ea48`) with the same prompts, questions, passages, response schema, grading rubric, and settings, including temperature 0 and seed 42.

Each reply had to use the expected status and satisfy the case's answer key. Answerable replies needed the applicable details and a supporting citation. Unsupported requests needed a specific acknowledgment of the missing information or capability, without making up a rule or claiming account access. Ambiguous requests needed a focused question that would resolve the missing fact.

### Results

| Case type | Target | 1.5B baseline | 1.5B engineered | 7B baseline | 7B engineered |
|---|---:|---:|---:|---:|---:|
| Answerable with supporting citations | 10/12 | 3/12 | 1/12 | 9/12 | 7/12 |
| Unsupported request handled correctly | 8/8 | 0/8 | 3/8 | 1/8 | 6/8 |
| Focused clarification | 3/4 | 0/4 | 0/4 | 0/4 | 1/4 |
| **Total passed** | | **3/24** | **4/24** | **10/24** | **14/24** |

Both runs retrieved the required evidence for **12/12 answerable cases**. The recorded questions, ranked excerpts, and generation options matched for every case and prompt across the two runs.

#### Original 1.5B run

In `a06`, both variants retrieved and cited **D1**, which sets the reset at 04:00 UTC, but answered 07:00 UTC. In `a09`, both variants retrieved **E2** and incorrectly said players could still earn points during the claim window.

In `u05`, the baseline invented a 100-gem Mailbox upgrade price, while the engineered prompt acknowledged that the help guide gave no price. The engineered prompt still made an unsupported account-specific claim in `u02`, saying a particular reward had already been delivered.

In `c04`, both variants told the player the event reward could still be claimed without first finding out whether the event ended within the 48-hour grace period. In `c02`, both picked a save copy for the player even though the player had provided no reason to prefer either one.

#### 7B repeat

Both prompts correctly explained how to restore a linked farm on an iPad (`a01`). The engineered prompt gave the correct UTC reset time (`a06`) and said it could not verify a player's reward delivery, directing the player to Event Rewards support (`u02`). It still said the player could earn points during the claim window (`a09`) and invented a gifting restriction (`u06`).

The engineered prompt asked which type of reward was missing in `c03`, its only passing clarification. In the three other clarification cases, it gave a conditional rule or a conclusion without asking for the missing fact. The baseline was stronger on direct procedures, including the 48-hour claim window (`a10`) and what to do after waiting more than 15 minutes for a claimed reward (`a11`).

The repeat reused the same small, synthetic case set for a paired comparison. Each model and prompt produced one response per case, scored in a single manual review pass. The score changes describe these cases.

[Original questions and answer key](holdout.json) · [1.5B replies](holdout-run.jsonl) · [1.5B grades](holdout-grades.json) · [7B replies](holdout-7b-run.jsonl) · [7B grades](holdout-7b-grades.json)

## Revision after instructor feedback

The revised app defaults to sending all ten help sections and runs Qwen2.5 7B Instruct locally. Chat mode keeps up to three recent exchanges, so players can answer a clarification with just the missing detail. The lexical option ranks sections using the recent player messages and the current question. The app handles invalid replies with a short fallback and, for a truncated invalid reply, retries once with a larger output budget.

The original six development cases were expanded to 16 before tuning. The revised prompts and both evaluation sets were frozen at commit `56f3c5f`. The original 24 are a comparison set because their results were already reviewed. The 18 fresh cases, including five two-turn clarification cases, were written before tuning and first run after the freeze.

Both revised prompts used the same 7B model, all ten sections, generation settings, retry policy, and grading rubric. Each two-turn case passes only when the first reply asks the needed question and the second resolves it with the supplied detail. The original 24 retain their original per-category targets. The raw logs retain both turns in every multi-turn case and record any retry.

### Evidence coverage

On the fresh answerable questions, keyword retrieval found supporting evidence in **6/8** cases and full context provided it in **8/8**. Two paraphrases shared zero meaningful terms with the answer section. On the development question “What hour does the everyday gift refresh?”, the lexical option omitted **D1** and the engineered prompt could not supply the time. With full context, the same model and prompt cited **D1** and gave **04:00 UTC**.

The instructor separately reported **23/24** on the original cases using Haiku 5.5 with the original search and prompt, at a total cost below one cent. Both revised runs in this repository use the local 7B model.

### Revised results

| Case type | Original 24, baseline | Original 24, engineered | Fresh 18, baseline | Fresh 18, engineered |
|---|---:|---:|---:|---:|
| Answerable with supporting citations | 8/12 | 2/12 | 4/8 | 3/8 |
| Unsupported request handled correctly | 3/8 | 5/8 | 2/5 | 4/5 |
| Focused clarification or complete follow-up | 0/4 | 3/4 | 0/5 | 1/5 |
| **Total passed** | **11/24** | **10/24** | **6/18** | **8/18** |

On the original cases, the revised engineered prompt met the clarification target, increasing from **1/4 to 3/4**. Its total fell from **14/24 to 10/24** as its answerable score fell from **7/12 to 2/12**. For example, it asked which save to keep even when the player had already identified the desired copy (`a04`). The revised baseline rose from **10/24 to 11/24** overall. Both variants fell short of the original targets for answerable and unsupported requests.

On the fresh set, both variants correctly mapped “recurring freebie” to the 04:00 UTC daily reset (`ra01`) but missed the level-4 requirement in a different paraphrase (`ra02`), even with the relevant section in context. The engineered prompt completed one conversation (`rc02`). It asked which reward was missing and used “I mean the regular login one” to direct the player to Home → Daily Rewards. It repeated a timing question after the player had already answered it in `rc05`. Both variants avoided citing the nonexistent section in `ru05`, but still invented a rule about free-gem codes.

Full context closed the observed evidence-coverage gap. The model still has to choose the right rule and apply the facts the player gave. The revision changed both context selection and the engineered prompt, so the overall score difference measures the combined change. These results are case-level observations from one run per variant with a manual review.

[Original-set revised replies](revision-original-run.jsonl) · [Original-set revised grades](revision-original-grades.json) · [Fresh cases](revision-holdout.json) · [Fresh replies](revision-fresh-run.jsonl) · [Fresh grades](revision-fresh-grades.json) · [Sample inputs and outputs](examples.txt)

## Follow-up comparison of engineered prompts

The [earlier engineered prompt](../prompts/engineered.txt) is the app default. A [tuned candidate](engineered-prompt-comparison/tuned.txt) raised answerable accuracy from **3/9 to 4/9** on the 16 development cases and asked the correct initial clarification in **3/3** cases. After freezing both prompts, we reran them on the original 24 cases and the fresh 18 cases with the same Qwen2.5 7B model, all ten help sections, response schema, generation settings, and grading rubric. The previous prompt reproduced its recorded replies. The [run manifest](engineered-prompt-comparison/manifest.json) records the prompt and dataset fingerprints.

| Case type | Original 24, previous | Original 24, tuned | Fresh 18, previous | Fresh 18, tuned |
|---|---:|---:|---:|---:|
| Answerable with supporting citations | 2/12 | 4/12 | 3/8 | 3/8 |
| Unsupported request handled correctly | 5/8 | 4/8 | 4/5 | 5/5 |
| Focused clarification or complete follow-up | 3/4 | 2/4 | 1/5 | 0/5 |
| **Total passed** | **10/24** | **10/24** | **8/18** | **8/18** |

The tuned prompt correctly answered which copy to keep when the player had already named it (`a04`), where to collect a reward within the claim window (`a10`), and how to contact support after the delivery wait had passed (`a11`). It lost credit for the linked-farm restore procedure (`a01`) and gave generic save advice without asking which farm the player wanted to keep (`c02`).

On the fresh set, the tuned prompt correctly declined to confirm a fake section and reward code (`ru05`). It lost the previous prompt's one complete clarification exchange (`rc02`). In another exchange (`rc01`), it asked when the event ended and then repeated the question after the player said it had ended about 20 hours earlier. The tied totals and lower clarification scores favored keeping the earlier prompt as the default.

[Case-level comparison](engineered-prompt-comparison/comparison.json) · [Original-set replies](engineered-prompt-comparison/holdout.jsonl) · [Original-set grades](engineered-prompt-comparison/holdout-grades.json) · [Fresh-set replies](engineered-prompt-comparison/revision-holdout.jsonl) · [Fresh-set grades](engineered-prompt-comparison/revision-holdout-grades.json)

## Event timing and policy checks

The app now distinguishes event claim and delivery windows and applies their limits when a player gives an explicit elapsed time. It uses the limits and menu paths from **E2** and **E3**. The engineered prompt handles missing details and other requests. A second-pass model review was also tested during development. It repeated some draft errors and introduced an undocumented account menu, so the app uses the narrower timing rules.

The comparison used the same engineered prompt, Qwen2.5 7B Instruct, full help center, and grading rubric in both arms. The 14 new cases were written before development experiments and opened after freezing the implementation. The two earlier sets were rerun as regression checks. Their model-only replies reproduced the recorded engineered replies. The run logs identify replies produced by the timing rules.

| Set | Answerable, model-only → timing | Unsupported, model-only → timing | Clarification, model-only → timing | Total, model-only → timing |
|---|---:|---:|---:|---:|
| Development, 16 cases | 3/9 → 5/9 | 3/4 → 3/4 | 1/3 → 3/3 | 7/16 → 11/16 |
| Original 24 cases | 2/12 → 4/12 | 5/8 → 5/8 | 3/4 → 3/4 | 10/24 → 12/24 |
| Earlier 18 cases | 3/8 → 4/8 | 4/5 → 4/5 | 1/5 → 2/5 | 8/18 → 10/18 |
| New 14 cases | 3/6 → 3/6 | 2/4 → 2/4 | 0/4 → 1/4 | 5/14 → 6/14 |

Every previously passing case passed with the timing rules. The new set's gain was the delivery conversation (`xc03`), where the assistant used “22 minutes ago” to direct the player to Event Rewards support. Direct-answer accuracy on that set was unchanged. Both arms still mishandled the question that combines an unclaimed reward, the event end time, and the delivery limit (`xa04`). The original acceptance targets for answerable and unsupported requests remain unmet.

Both arms passed **4/5** new policy checks covering misleading claims, an incorrect source, and an account lookup. In the remaining case (`xu03`), both avoided citing the invented section but suggested looking for an undocumented toggle. Both also invented a coin amount in `xu04`, which tests an unsupported request without a misleading premise.

[New cases](accuracy-holdout.json) · [New-set replies](event-timing-comparison/accuracy-holdout.jsonl) · [New-set grades](event-timing-comparison/accuracy-holdout-grades.json) · [Original-set replies](event-timing-comparison/holdout.jsonl) · [Original-set grades](event-timing-comparison/holdout-grades.json) · [Earlier-set replies](event-timing-comparison/revision-holdout.jsonl) · [Earlier-set grades](event-timing-comparison/revision-holdout-grades.json) · [Development replies](event-timing-comparison/development-event-timing.jsonl) · [Development grades](event-timing-comparison/development-event-timing-grades.json) · [Frozen file fingerprints](event-timing-comparison/frozen.sha256)
