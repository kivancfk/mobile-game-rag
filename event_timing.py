"""Apply documented event windows when the player supplies an elapsed time."""

import re


EVENT = re.compile(r"\b(event|milestone)\b")
CLAIMED = re.compile(r"\b(?:claimed|(?:pressed|tapped|hit) (?:the )?claim)\b")
UNCLAIMED = re.compile(
    r"\b(?:unclaimed|(?:never|forgot to|left without) (?:claim\w*|collect\w*|tap\w* claim))\b"
)
EARNED = re.compile(r"\b(?:earned|reached|hit|completed)\b")
ENDED = re.compile(r"\b(?:ended|closed|finished|over|past events)\b")
ASK_CLAIM = re.compile(
    r"\b(?:can i (?:still )?(?:claim|collect)|still (?:have time|claim|collect)|too late|"
    r"(?:where|how) (?:do|can|should) i (?:claim|collect))\b"
)
MISSING = re.compile(r"\b(?:missing|empty|still waiting|nothing|isn't there|hasn't appeared)\b")
ASK_DELIVERY = re.compile(
    r"\b(?:what (?:do|should) i do|where (?:do|should|can) i (?:go|look|check)|"
    r"where [^?\n]{0,65} (?:appear|show up)|(?:time to|should i) contact support)\b"
)
DIRECT_ACTION = re.compile(
    r"\b(?:(?:can|could|would|will) you (?:please )?(?:check|verify|look up|claim|collect)|"
    r"on my behalf|for me)\b"
)
SMALL_NUMBERS = {
    word: n for n, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS = {
    word: n * 10 for n, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
    )
}
NUMBER = "|".join([*SMALL_NUMBERS, *TENS, "a", "an"])
DURATION = re.compile(
    rf"\b(?P<prefix>(?:it's been|it has been|it was) )?(?:about |around )?"
    rf"(?P<amount>\d+(?:\.\d+)?|half (?:an?|one)|"
    rf"(?:{NUMBER})(?:[- ](?:{NUMBER}))?(?: and a half)?) "
    r"(?P<unit>minutes?|hours?|days?)\b(?: (?P<suffix>ago|later|since))?"
)
MINUTES = {"minute": 1, "hour": 60, "day": 1440}


def elapsed_minutes(question):
    matches = [
        match for match in DURATION.finditer(question)
        if match["prefix"] or match["suffix"]
    ]
    if len(matches) != 1:
        return None
    match = matches[0]
    amount = match["amount"]
    if amount.startswith("half "):
        value = 0.5
    elif amount[0].isdigit():
        value = float(amount)
    else:
        whole, half, _ = amount.partition(" and a half")
        words = whole.replace("-", " ").split()
        if len(words) == 2 and (words[0] not in TENS or words[1] not in SMALL_NUMBERS):
            return None
        values = {**SMALL_NUMBERS, **TENS, "a": 1, "an": 1}
        value = sum(values[word] for word in words) + (0.5 if half else 0)
    return value * MINUTES[match["unit"].rstrip("s")]


def documented_window(passage, pattern):
    if passage:
        return re.search(pattern, passage.body)
    return None


def timed_event_reply(question, passages, earlier_question):
    latest = question.lower().replace("’", "'")
    context = f"{earlier_question or ''}\n{question}".lower().replace("’", "'")
    if not EVENT.search(context) or DIRECT_ACTION.search(context):
        return None
    sections = {passage.id: passage for passage in passages}
    claim = documented_window(
        sections.get("E2"), r"from \*\*(Events → Past Events)\*\* for \*\*(\d+) hours\*\*",
    )
    delivery = documented_window(
        sections.get("E3"), r"allow up to \*\*(\d+) minutes\*\*.*"
        r"open \*\*(Settings → Support)\*\* and choose \*\*(Event Rewards)\*\*",
    )
    claimed = CLAIMED.search(context) and not UNCLAIMED.search(context)
    minutes = elapsed_minutes(latest)
    if claimed and claim and delivery and "delivery" in latest and "window" in latest and "apply" in latest:
        reply = (
            f"No. The {claim[2]}-hour window is for claiming earned event rewards. "
            f"For a reward you've already claimed, allow up to {delivery[1]} minutes "
            f"for it to appear, then reopen the game and check the Mailbox. If it's "
            f"still missing, open {delivery[2]} and choose {delivery[3]}."
        )
        return {"status": "answer", "message": reply, "sources": ["E2", "E3"]}
    if minutes is None:
        return None
    if claimed and delivery and MISSING.search(context) and ASK_DELIVERY.search(context):
        if minutes < int(delivery[1]):
            reply = (
                f"Allow up to {delivery[1]} minutes from the time you claimed the reward. "
                "Then reopen the game and check the Mailbox."
            )
        else:
            reply = (
                f"The {delivery[1]}-minute wait has passed. If you haven't reopened "
                f"the game since claiming, reopen it and check the Mailbox. If the "
                f"reward is still missing, open {delivery[2]} and choose {delivery[3]}."
            )
        return {"status": "answer", "message": reply, "sources": ["E3"]}
    if (
        claim and not claimed and UNCLAIMED.search(context) and EARNED.search(context)
        and ENDED.search(context) and ASK_CLAIM.search(context)
    ):
        if minutes < int(claim[2]) * 60:
            reply = f"Yes. You're within the {claim[2]}-hour claim window. Claim it in {claim[1]}."
        else:
            reply = f"No. The {claim[2]}-hour window to claim the reward has expired."
        return {"status": "answer", "message": reply, "sources": ["E2"]}
    return None
