"""Retrieve Harbor Sprouts help articles and answer player questions with Ollama."""

import argparse
from collections import Counter, deque
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from event_timing import timed_event_reply


ROOT = Path(__file__).resolve().parent
MODEL = "qwen2.5:7b-instruct"
ENDPOINT = "http://127.0.0.1:11434/api/chat"
MODEL_OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 220}
RETRY_TOKEN_LIMIT = 440
CONTEXT_MODES = ("full", "lexical")
VARIANTS = ("baseline", "engineered")
STATUSES = ("answer", "clarify", "unavailable")
FALLBACK = "I couldn't complete that request. Please try again in a moment."
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": list(STATUSES)},
        "message": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "message", "sources"],
    "additionalProperties": False,
}
SECTION = re.compile(r"^## \[([A-Z]+\d+)\] (.+)$", re.MULTILINE)
STOP_WORDS = set(
    "a am an and are as at be been but by can could did do does for from had has have "
    "how i if in is it its me my of on or our please should so that the their them "
    "there they this to was were what when where which who will with would you your".split()
)


class ModelError(Exception):
    """The local model service could not complete a request."""


@dataclass(frozen=True)
class Passage:
    id: str
    title: str
    body: str


def terms(text):
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP_WORDS]


class HelpCenter:
    def __init__(self):
        self.passages = {}
        for file in sorted((ROOT / "help-center").glob("*.md")):
            text = file.read_text(encoding="utf-8")
            headings = list(SECTION.finditer(text))
            for heading, following in zip(headings, headings[1:] + [None]):
                section_id, title = heading.groups()
                end = following.start() if following else len(text)
                body = text[heading.end():end].strip()
                if section_id in self.passages or not body:
                    raise ValueError(f"Duplicate or empty help section {section_id} in {file.name}")
                self.passages[section_id] = Passage(section_id, title, body)
        if not self.passages:
            raise ValueError("No help center sections found.")
        self.words = {
            passage.id: Counter(terms(passage.title) * 2 + terms(passage.body))
            for passage in self.passages.values()
        }
        self.document_frequency = Counter(term for words in self.words.values() for term in words)

    def retrieve(self, question, limit=4):
        query = set(terms(question))
        size = len(self.passages)
        scores = []
        for section_id, counts in self.words.items():
            overlap = sorted(query & counts.keys())
            score = sum(
                (1 + math.log(counts[word]))
                * (1 + math.log((size + 1) / (self.document_frequency[word] + 1)))
                for word in overlap
            )
            if score:
                scores.append((score, section_id))
        scores.sort(key=lambda item: (-item[0], item[1]))
        return [self.passages[section_id] for _, section_id in scores[:limit]]

    def select(self, question, mode):
        if mode == "full":
            return list(self.passages.values())
        return self.retrieve(question)


def unresolved_question(history):
    pending = None
    for earlier, reply in reversed(history):
        if not reply or reply["status"] != "clarify":
            break
        pending = earlier
    return pending


def messages_for(question, passages, variant, history=()):
    prompt_dir = ROOT / "prompts"
    prompt = (prompt_dir / f"{variant}.txt").read_text(encoding="utf-8").strip()
    contract = (prompt_dir / "response-format.txt").read_text(encoding="utf-8").strip()
    excerpts = [{"id": p.id, "title": p.title, "text": p.body} for p in passages]
    current = {"help_excerpts": excerpts}
    if history:
        current["conversation"] = [
            {"player": earlier, "support": reply["message"] if reply else None}
            for earlier, reply in history
        ]
        original = unresolved_question(history)
        if original:
            question = f"{original}\nLatest detail supplied by the player: {question}"
    current["player_question"] = question
    return [
        {"role": "system", "content": f"{prompt}\n\n{contract}"},
        {"role": "user", "content": json.dumps(current)},
    ]


def parse_reply(raw, passages):
    try:
        response = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None, "The model output is not valid JSON."
    if (
        not isinstance(response, dict)
        or response.keys() != RESPONSE_SCHEMA["properties"].keys()
        or response["status"] not in STATUSES
        or not isinstance(response["message"], str)
        or not response["message"].strip()
        or not isinstance(response["sources"], list)
        or not all(isinstance(source, str) for source in response["sources"])
    ):
        return None, "The model output does not match the response format."
    allowed = {passage.id for passage in passages}
    invalid = sorted(set(response["sources"]) - allowed)
    if invalid:
        return response, f"Response cites sections outside the retrieved excerpts: {', '.join(invalid)}."
    if response["status"] == "answer" and not response["sources"]:
        return response, "A resolved answer is missing a source citation."
    return response, None


class Ollama:
    def __init__(self, model=MODEL):
        self.model = model

    def answer(self, question, passages, variant, history=()):
        messages = messages_for(question, passages, variant, history)
        first = self.request(messages, passages, MODEL_OPTIONS)
        if not first["issue"] or first["finish_reason"] != "length":
            return first
        options = {**MODEL_OPTIONS, "num_predict": RETRY_TOKEN_LIMIT}
        retry = self.request(messages, passages, options)
        retry["latency_ms"] += first["latency_ms"]
        return {**retry, "first_attempt": first, "retry_num_predict": RETRY_TOKEN_LIMIT}

    def request(self, messages, passages, options):
        request = Request(
            ENDPOINT,
            data=json.dumps({
                "model": self.model,
                "messages": messages,
                "format": RESPONSE_SCHEMA,
                "options": options,
                "stream": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        started = perf_counter()
        try:
            with urlopen(request, timeout=90) as handle:
                data = json.load(handle)
            raw = data["message"]["content"]
        except HTTPError as exc:
            detail = exc.read(600).decode("utf-8", "replace")
            raise ModelError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            raise ModelError(f"Could not reach local Ollama at {ENDPOINT}: {exc}") from exc
        except (ValueError, TypeError, KeyError) as exc:
            raise ModelError("Ollama returned an unreadable response.") from exc
        response, issue = parse_reply(raw, passages)
        return {
            "response": response,
            "issue": issue,
            "raw": raw,
            "latency_ms": round((perf_counter() - started) * 1000),
            "prompt_tokens": data.get("prompt_eval_count"),
            "output_tokens": data.get("eval_count"),
            "finish_reason": data.get("done_reason"),
        }


class ChatSession:
    def __init__(self, help_center, client, variant, context_mode, event_timing=False):
        self.help_center = help_center
        self.client = client
        self.variant = variant
        self.context_mode = context_mode
        self.event_timing = event_timing
        self.history = deque(maxlen=3)

    def reset(self):
        self.history.clear()

    def ask(self, question):
        started = perf_counter()
        earlier_questions = [previous for previous, _ in self.history]
        query = "\n".join([*earlier_questions, question])
        passages = self.help_center.select(query, self.context_mode)
        reply = None
        if self.event_timing:
            reply = timed_event_reply(question, passages, unresolved_question(self.history))
        if reply:
            result = {
                "response": reply, "issue": None, "raw": json.dumps(reply, ensure_ascii=False),
                "latency_ms": round((perf_counter() - started) * 1000), "source": "event_timing",
            }
        else:
            result = self.client.answer(question, passages, self.variant, self.history)
        self.history.append((question, None if result["issue"] else result["response"]))
        return {**result, "question": question, "retrieved": [passage.id for passage in passages]}


def print_reply(session, question, show_retrieval):
    try:
        result = session.ask(question)
    except (ModelError, OSError):
        print(FALLBACK)
        return 1
    if result["issue"]:
        print(FALLBACK)
        return 1
    response = result["response"]
    print(response["message"])
    for section_id in dict.fromkeys(response["sources"]):
        print(f"[{section_id}] {session.help_center.passages[section_id].title}")
    if show_retrieval:
        print("Context:", ", ".join(result["retrieved"]) or "(none)")
    return 0


def chat(session, show_retrieval):
    print("Harbor Sprouts Support. Type /reset for a new topic or /quit to exit.")
    while True:
        try:
            question = input("You > ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if question == "/quit":
            return 0
        if question == "/reset":
            session.reset()
            print("Started a new conversation.")
        elif question:
            print_reply(session, question, show_retrieval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="A player support question in English. Omit it to chat.")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--variant", choices=VARIANTS, default="engineered")
    parser.add_argument("--context", choices=CONTEXT_MODES, default="full")
    parser.add_argument("--model-only", action="store_true", help="Skip the event timing rules.")
    parser.add_argument("--show-retrieval", action="store_true")
    args = parser.parse_args()
    if args.question is not None and not args.question.strip():
        parser.error("Enter a nonempty question.")
    try:
        session = ChatSession(
            HelpCenter(), Ollama(args.model), args.variant, args.context,
            event_timing=args.variant == "engineered" and not args.model_only,
        )
    except (ValueError, OSError):
        print(FALLBACK)
        return 1
    if args.question is None:
        return chat(session, args.show_retrieval)
    return print_reply(session, args.question, args.show_retrieval)


if __name__ == "__main__":
    sys.exit(main())
