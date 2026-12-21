"""Topics and praise-or-complaint per topic for each review's words, from a model running locally in Ollama (nothing leaves this
machine). Stored on reviews.topic_tags as {"h": md5 of the text, "m": model, "t": {topic: "positive" | "negative"}}; the dashboard
adds it to its keyword rules' topics while the review's text is still the one that was tagged.

    python run.py alerts tags --every 30        (needs Ollama with the model: `ollama pull gemma3:4b`)

Newest reviews first, REVIEW_TAG_MAX_PER_RUN at a time, so a backlog is worked through over several runs."""

import hashlib
import json

from . import config as cfg, db
from .common import log

URL = cfg.text("OLLAMA_URL", "http://localhost:11434")
MODEL = cfg.text("REVIEW_TAG_MODEL", "gemma3:4b")
MAX_PER_RUN = cfg.integer("REVIEW_TAG_MAX_PER_RUN", 200)
MAX_FAILURES = 5  # in a row: the model or Ollama is in trouble, leave the rest for the next run

# the same slugs as apps/reviews/topics.py
TOPICS = {
    "food_safety": "stomach ache, food poisoning, vomiting, hair, insects, hospital, anything unsafe to eat",
    "cold": "food arrived cold or not hot",
    "freshness": "stale, old, rotten, spoiled, bad smell, reheated, frozen",
    "taste": "taste, flavour, bland, too salty or spicy, seasoning",
    "quality": "overall quality, below expectations, quality dropped, not like before",
    "cooking": "undercooked, burnt, dry, oily, soggy, hard, chewy",
    "items": "wrong item, missing item, missing sauce, drink or cutlery, not what was ordered",
    "quantity": "portion size, too little, small pieces",
    "price": "price, value for money, too expensive, waste of money",
    "packaging": "packaging, box, spill, leak, not sealed",
    "service": "delivery delay, delivery partner, customer support, refund, rude staff",
}
PROMPT = """You tag food-delivery restaurant reviews (English, Hindi or Hinglish).
Topics: {topics}
Reply with JSON only: {{"topics": {{"<topic>": "positive" or "negative"}}}}
Use only topics the review actually talks about, and the sentiment the customer has about that topic. A review that talks about none of them gets {{"topics": {{}}}}.
Rules:
- packaging: only when they speak about the box, wrapper, seal, spill or leak. Cold, stale or wrong food is not packaging.
- quality: only when they use the idea of quality itself or say it has dropped. "good food", "bad burger" or "worst experience" is not quality.
- food_safety: only illness, hair, insects or mould. A bad smell or bad taste is not food_safety.
- price: only when money, price or value is mentioned.
- "cold" is about food temperature; "quantity" is about how much food there was.
When unsure about a topic, leave it out.
Star rating: {rating}
Review: {body}"""


def ask(body: str, rating) -> dict[str, str]:
    """{topic: "positive" | "negative"} for one review. Raises when Ollama cannot be reached or answers something else."""
    import requests

    topics = "; ".join(f"{k} ({v})" for k, v in TOPICS.items())
    prompt = PROMPT.format(topics=topics, rating="" if rating is None else float(rating), body=body[:700])
    r = requests.post(f"{URL}/api/chat", timeout=180, json={"model": MODEL, "stream": False, "format": "json",
                      "options": {"temperature": 0}, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    got = json.loads(r.json()["message"]["content"]).get("topics") or {}
    return {k: v for k, v in got.items() if k in TOPICS and v in ("positive", "negative")}


def waiting(cur, limit: int) -> list[dict]:
    """Reviews with words and no tags yet, or whose words changed since they were tagged. Newest first."""
    cur.execute("""SELECT id, body, rating FROM reviews
                   WHERE btrim(body) <> '' AND (topic_tags IS NULL OR topic_tags->>'h' <> md5(body))
                   ORDER BY reviewed_at DESC LIMIT %s""", (limit,))
    return cur.fetchall()


def save(cur, review_id: int, body: str, tags: dict) -> None:
    value = {"h": hashlib.md5(body.encode()).hexdigest(), "m": MODEL, "t": tags}
    cur.execute("UPDATE reviews SET topic_tags = %s::jsonb WHERE id = %s", (json.dumps(value), review_id))


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    with db.transaction() as cur:
        rows = waiting(cur, MAX_PER_RUN)
    if not rows:
        log.info("review tags: nothing to tag")
        return True
    done = failed = in_a_row = 0
    for row in rows:
        try:
            tags = ask(row["body"], row["rating"])
        except Exception as e:  # noqa: BLE001  one odd answer must not stop the rest
            failed, in_a_row = failed + 1, in_a_row + 1
            log.warning("review tags: review %s not tagged: %s", row["id"], e)
            if in_a_row >= MAX_FAILURES:
                log.error("review tags: %s reviews in a row failed; is Ollama running at %s with %s? (%s)", in_a_row, URL, MODEL, e)
                break
            continue
        in_a_row = 0
        with db.transaction() as cur:
            save(cur, row["id"], row["body"], tags)
        done += 1
    log.info("review tags: %s tagged, %s failed, with %s", done, failed, MODEL)
    return in_a_row < MAX_FAILURES
