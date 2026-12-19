#!/usr/bin/env python3
"""
CS102 Course Assistant - a small RAG (Retrieval-Augmented Generation) app.

Students ask questions about the course. The app:
  1. splits the course documents in docs/ into chunks (one per section),
  2. turns every chunk into an embedding vector (cached in index.json),
  3. embeds the question and finds the most similar chunks (cosine similarity),
  4. sends only those chunks to the LLM, which answers from them and cites sources,
  5. says "not found" instead of guessing when nothing relevant is retrieved.

Run:
    python app.py                     # interactive chat
    python app.py --ask "question"    # one question
    python app.py --test              # run the test questions, write test_results.md
    python app.py --mock              # offline demo: no API key, no cost

The API key is read from a .env file (OPENAI_API_KEY=...). Never commit .env.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- settings
BASE_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
INDEX_FILE = BASE_DIR / "index.json"
RESULTS_FILE = BASE_DIR / "test_results.md"

CHAT_MODEL = "gpt-5.4-mini"
EMBED_MODEL = "text-embedding-3-small"
TOP_K = 3                # how many chunks to send to the LLM
MIN_SCORE = 0.20         # below this similarity a chunk counts as "not relevant"

# USD per 1M tokens (https://openai.com/api/pricing/, checked December 2026)
PRICES = {CHAT_MODEL: {"input": 0.75, "output": 4.50}, EMBED_MODEL: {"input": 0.02}}

NOT_FOUND = ("I couldn't find this in the CS102 course documents. "
             "Please ask the TA team at cs102-tas@example.edu.")

SYSTEM_PROMPT = f"""You are the CS102 Course Assistant for students.
Answer ONLY from the course document excerpts given in the user message.
Rules:
- If the excerpts do not contain the answer, reply exactly: "{NOT_FOUND}"
- Do not use outside knowledge and do not guess dates, numbers or names.
- Keep answers short and clear (2 to 5 sentences or a short list).
- After the answer, list the sources you used as [file > section].
- Reply in the same language as the student's question (Arabic or English)."""

TEST_QUESTIONS = [
    ("What percentage of the grade is the final exam?", "35% (grading_policy > Grade breakdown)"),
    ("Can I submit a lab late? What is the penalty?", "10% per day, zero after 3 days (lab_rules > Late submission)"),
    ("When are the TA office hours?", "Tue and Thu 13:00-15:00, Lab 3 (syllabus > Office hours)"),
    ("I missed the midterm because I was sick. What happens?", "Make-up in week 9 if excuse submitted within 7 days (grading_policy > Missed midterm)"),
    ("Can I use ChatGPT to write my lab code?", "No; only to explain concepts and errors (lab_rules > Using AI tools)"),
    ("امتى ميعاد الامتحان النهائي؟", "Wednesday 2 June 2027, 09:00, Main Exam Hall - answered in Arabic (syllabus > Weekly schedule)"),
    ("If my total is 65 but I got 25% in the final exam, do I pass?", "No; at least 30% in the final is required (grading_policy > Passing the course)"),
    ("Who is the dean of the faculty?", "Not in the documents -> should say not found"),
    ("What is the capital of France?", "Out of scope -> should say not found"),
]


# ---------------------------------------------------------------- .env loading
def load_env_file() -> None:
    """Read KEY=VALUE lines from .env next to this script (no extra library needed)."""
    env_path = BASE_DIR / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# ---------------------------------------------------------------- 1. chunking
def load_chunks() -> list[dict]:
    """Split every .md/.txt file in docs/ into one chunk per '## ' section."""
    chunks = []
    for path in sorted(DOCS_DIR.glob("*.md")) + sorted(DOCS_DIR.glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        title = path.stem
        for part in re.split(r"\n(?=## )", text):
            lines = part.strip().splitlines()
            if not lines:
                continue
            if lines[0].startswith("# "):           # the document title line
                lines.pop(0)
                section = "Introduction"
            else:
                section = lines.pop(0).lstrip("#").strip()
            body = "\n".join(lines).strip()
            if body:
                chunks.append({"source": f"{title} > {section}", "text": body})
    return chunks


# ---------------------------------------------------------------- 2. embeddings
class Embedder:
    """Real OpenAI embeddings, or a simple offline word-count version for --mock."""

    def __init__(self, client, mock: bool):
        self.client, self.mock = client, mock
        self.tokens_used = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self.mock:
            return [self._mock_vector(t) for t in texts]
        response = self.client.embeddings.create(model=EMBED_MODEL, input=texts)
        self.tokens_used += response.usage.total_tokens
        return [item.embedding for item in response.data]

    @staticmethod
    def _mock_vector(text: str, dims: int = 512) -> list[float]:
        stop = {"the", "a", "an", "is", "are", "to", "of", "and", "or", "in", "on", "for",
                "my", "i", "can", "what", "do", "be", "it", "if", "by", "with", "at", "who"}
        vec = [0.0] * dims
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            if word not in stop:
                word = word[:-1] if word.endswith("s") and len(word) > 3 else word
                vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % dims] += 1.0
        return vec


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def build_index(embedder: Embedder) -> list[dict]:
    """Embed all chunks, re-using index.json if the documents have not changed."""
    chunks = load_chunks()
    if not chunks:
        sys.exit(f"No documents found in {DOCS_DIR}. Add .md or .txt files.")
    fingerprint = hashlib.sha256(json.dumps(chunks).encode()).hexdigest()
    mode = "mock" if embedder.mock else EMBED_MODEL

    if INDEX_FILE.is_file():
        cached = json.loads(INDEX_FILE.read_text(encoding="utf-8"))
        if cached.get("fingerprint") == fingerprint and cached.get("mode") == mode:
            print(f"Loaded index: {len(cached['chunks'])} chunks from {len(list(DOCS_DIR.iterdir()))} files (cached).")
            return cached["chunks"]

    print(f"Building index: embedding {len(chunks)} chunks...")
    vectors = embedder.embed([f"{c['source']}\n{c['text']}" for c in chunks])
    for chunk, vector in zip(chunks, vectors):
        chunk["vector"] = vector
    INDEX_FILE.write_text(json.dumps({"fingerprint": fingerprint, "mode": mode,
                                      "chunks": chunks}), encoding="utf-8")
    print(f"Index saved to {INDEX_FILE.name} ({embedder.tokens_used:,} embedding tokens).")
    return chunks


# ---------------------------------------------------------------- 3. retrieval
def retrieve(question: str, index: list[dict], embedder: Embedder) -> list[dict]:
    q_vec = embedder.embed([question])[0]
    scored = [{**c, "score": cosine(q_vec, c["vector"])} for c in index]
    scored.sort(key=lambda c: c["score"], reverse=True)
    return [c for c in scored[:TOP_K] if c["score"] >= MIN_SCORE]


# ---------------------------------------------------------------- 4. generation
class Assistant:
    def __init__(self, mock: bool = False):
        self.mock = mock
        client = None
        if not mock:
            load_env_file()
            if not os.getenv("OPENAI_API_KEY"):
                sys.exit("OPENAI_API_KEY not found. Copy .env.example to .env and add your key, "
                         "or run with --mock.")
            try:
                from openai import OpenAI
            except ImportError:
                sys.exit("Missing package. Run: pip install -r requirements.txt")
            client = OpenAI()
        self.client = client
        self.embedder = Embedder(client, mock)
        self.index = build_index(self.embedder)
        self.total = {"chat_in": 0, "chat_out": 0, "cost": 0.0, "questions": 0}

    def ask(self, question: str) -> dict:
        start = time.perf_counter()
        embed_before = self.embedder.tokens_used
        hits = retrieve(question, self.index, self.embedder)
        q_embed_tokens = self.embedder.tokens_used - embed_before

        usage = {"in": 0, "out": 0}
        if not hits:                         # nothing relevant: do not call the LLM
            answer = NOT_FOUND
        elif self.mock:
            answer = (f"[mock answer - top excerpt]\n{hits[0]['text'][:400]}\n"
                      f"Sources: [{hits[0]['source']}]")
        else:
            context = "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in hits)
            response = self.client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content":
                              f"Course document excerpts:\n\n{context}\n\nStudent question: {question}"}],
            )
            answer = (response.choices[0].message.content or "").strip()
            usage = {"in": response.usage.prompt_tokens, "out": response.usage.completion_tokens}

        cost = (usage["in"] * PRICES[CHAT_MODEL]["input"]
                + usage["out"] * PRICES[CHAT_MODEL]["output"]
                + q_embed_tokens * PRICES[EMBED_MODEL]["input"]) / 1_000_000
        self.total["chat_in"] += usage["in"]
        self.total["chat_out"] += usage["out"]
        self.total["cost"] += cost
        self.total["questions"] += 1
        return {"question": question, "answer": answer, "hits": hits, "tokens": usage,
                "cost": cost, "seconds": time.perf_counter() - start}


# ---------------------------------------------------------------- output
def print_result(r: dict) -> None:
    print(f"\nAssistant: {r['answer']}\n")
    if r["hits"]:
        print("  Retrieved: " + " | ".join(f"{h['source']} ({h['score']:.2f})" for h in r["hits"]))
    else:
        print(f"  Retrieved: nothing above similarity {MIN_SCORE} - LLM not called")
    print(f"  Tokens: {r['tokens']['in']} in / {r['tokens']['out']} out | "
          f"cost ${r['cost']:.6f} | {r['seconds']:.1f}s")


def run_tests(bot: Assistant) -> None:
    lines = [f"# Test results - CS102 Course Assistant\n",
             f"Run: {datetime.now():%Y-%m-%d %H:%M} | Chat model: {CHAT_MODEL} | "
             f"Embeddings: {EMBED_MODEL} | TOP_K={TOP_K}, MIN_SCORE={MIN_SCORE}"
             f"{' | MOCK MODE (no real LLM)' if bot.mock else ''}\n"]
    for n, (question, expected) in enumerate(TEST_QUESTIONS, 1):
        print(f"\n[{n}/{len(TEST_QUESTIONS)}] {question}")
        r = bot.ask(question)
        print_result(r)
        retrieved = "<br>".join(f"{h['source']} ({h['score']:.2f})" for h in r["hits"]) or "none"
        lines += [f"\n## Test {n}: {question}\n",
                  f"- **Expected:** {expected}",
                  f"- **Retrieved:** {retrieved.replace('<br>', '; ')}",
                  f"- **Tokens / cost:** {r['tokens']['in']} in, {r['tokens']['out']} out, ${r['cost']:.6f}",
                  f"- **Answer:**\n\n> " + r["answer"].replace("\n", "\n> "),
                  "\n- **Correct? / Observation:** <!-- fill in: Pass or Fail, and why -->\n"]
    lines.append(f"\n## Totals\n{bot.total['questions']} questions, "
                 f"{bot.total['chat_in']:,} input + {bot.total['chat_out']:,} output chat tokens, "
                 f"total cost ${bot.total['cost']:.6f}\n")
    RESULTS_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved {RESULTS_FILE.name}. Open it and fill in the 'Correct? / Observation' lines.")


def main() -> None:
    ap = argparse.ArgumentParser(description="CS102 Course Assistant (RAG)")
    ap.add_argument("--ask", help="ask one question and exit")
    ap.add_argument("--test", action="store_true", help="run test questions -> test_results.md")
    ap.add_argument("--mock", action="store_true", help="offline demo, no API key needed")
    args = ap.parse_args()

    bot = Assistant(mock=args.mock)
    if args.test:
        run_tests(bot)
        return
    if args.ask:
        print_result(bot.ask(args.ask))
        return

    print("\nCS102 Course Assistant. Ask about the course (English or Arabic).")
    print("Type 'exit' to quit.\n")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower().strip(" .!") in {"exit", "quit", "q"}:
            break
        if question:
            print_result(bot.ask(question))
            print()
    t = bot.total
    print(f"\nSession: {t['questions']} questions, {t['chat_in'] + t['chat_out']:,} chat tokens, "
          f"${t['cost']:.6f}")


if __name__ == "__main__":
    main()
