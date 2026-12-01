"""Rule-based support assistant ("Nova") driven by a JSON knowledge base.

Knowledge base: 'faq.json' (or 'sample_faq.json') next to this script, shaped like
    {"greetings": ["hello", ...],
     "faqs": [{"question": "...", "answer": "..."}, ...]}
If no file is found, the same content is built in, so the bot always runs.
(A file that is missing only its outer { } braces is accepted too.)

Features
  * Input normalisation + regex/keyword intents + FAQ matching by word overlap
  * Business hours (Mon-Fri 9-6 IST) with live "open now?" status and day follow-ups
  * Conversation states: GREETING -> IDENTIFY -> RESOLUTION -> EXIT
  * Context memory (name, last topic) and low-confidence fallbacks
  * Exit with 'bye', 'exit' or 'quit'
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILES = [os.path.join(BASE_DIR, n) for n in ("faq.json", "sample_faq.json")]

BOT_NAME = "Nova"
ORG_NAME = "Datheon"
IST = timezone(timedelta(hours=5, minutes=30))
FAQ_THRESHOLD = 0.4
INTENT_THRESHOLD = 0.5

GREETING, IDENTIFY, RESOLUTION, EXIT = "GREETING", "IDENTIFY", "RESOLUTION", "EXIT"

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
HOURS = {d: (9, 18) for d in DAYS[:5]}          # open, close (24h, IST)
HOURS.update({"saturday": None, "sunday": None})  # None = closed
HOURS_SUMMARY = "We operate Monday through Friday from 9:00 AM to 6:00 PM IST."

DEFAULT_DATA = {
    "greetings": ["hello", "hi", "hey", "good morning", "good afternoon"],
    "faqs": [
        {"question": "What are your hours of operation?", "answer": HOURS_SUMMARY},
        {"question": "How do I submit my internship project?",
         "answer": "You can submit your public GitHub repository link through your Student Workspace."},
        {"question": "When will I receive my certificate?",
         "answer": "Certificates are reviewed and issued within 3-5 business days after your code review."},
    ],
}
EXTRA_GREETINGS = ["good evening", "namaste", "hola"]

STOPWORDS = {
    "a", "an", "the", "is", "are", "do", "does", "i", "you", "my", "me", "to", "of",
    "how", "what", "can", "in", "on", "for", "it", "your", "and", "or", "there", "any",
    "have", "with", "this", "that", "be", "will", "about", "tell", "please", "get",
}

# Regex intents (weights add up, capped at 1.0). Greetings come from the JSON file.
INTENTS = {
    "hours": [(r"\b(hours?|timings?|opening|closing|schedule)\b", 0.8),
              (r"\b(open|close|closed|working)\b", 0.6),
              (r"\bwhen (are|do) you\b", 0.4)],
    "thanks": [(r"\b(thanks|thank you|thx|appreciate)\b", 1.0)],
    "help": [(r"\bhelp\b", 0.6), (r"\bwhat can you (do|answer)\b", 1.0),
             (r"\b(topics|options|menu)\b", 0.8)],
}

EXIT_RE = re.compile(r"^\s*(bye|goodbye|exit|quit|see you|good night)\b", re.I)
NO_RE = re.compile(r"^\s*(no|nope|nah|nothing|that'?s all|that is all|i'?m good|all good)\b", re.I)
YES_RE = re.compile(r"^\s*(yes|yeah|yep|sure|ok(ay)?)\b", re.I)
NAME_RE = re.compile(r"\b(?:my name is|call me|this is)\s+([a-z]+)", re.I)
DAY_RE = re.compile(r"\b(mon|tue|tues|wed|wednes|thu|thur|thurs|fri|sat|satur|sun)(?:day)?\b", re.I)


# ---------- knowledge base ----------
def read_json(path):
    """Load JSON; tolerate a file that lacks its outer braces."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    for candidate in (text, "{" + text):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return None


def parse_data(data):
    """Return (greetings, [(question, answer), ...]) from a loaded JSON object."""
    greetings, pairs = [], []
    items = data
    if isinstance(data, dict):
        greetings = [g for g in data.get("greetings", []) if isinstance(g, str)]
        items = next((data[k] for k in ("faqs", "questions", "faq", "data") if isinstance(data.get(k), list)), [])
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            q = item.get("question") or item.get("q")
            a = item.get("answer") or item.get("a") or item.get("response")
            if isinstance(q, str) and isinstance(a, str):
                pairs.append((q, a))
    return greetings, pairs


def load_knowledge():
    for path in DATA_FILES:
        data = read_json(path)
        if data is not None:
            greetings, faqs = parse_data(data)
            if faqs:
                return greetings or DEFAULT_DATA["greetings"], faqs
    return parse_data(DEFAULT_DATA)


# ---------- text helpers ----------
def normalize(text):
    text = re.sub(r"[^a-z0-9'\s]", " ", text.lower().strip())
    return re.sub(r"\s+", " ", text).strip()


def stem(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def tokens(text):
    return {stem(w) for w in normalize(text).split() if w not in STOPWORDS and len(w) > 1}


def score_intents(text):
    best, best_score = None, 0.0
    for name, patterns in INTENTS.items():
        score = min(1.0, sum(w for rx, w in patterns if re.search(rx, text)))
        if score > best_score:
            best, best_score = name, score
    return best, best_score


def match_faq(text, faqs):
    """Dice-coefficient overlap on content words; returns (answer, confidence)."""
    user = tokens(text)
    best, best_score = None, 0.0
    for question, answer in faqs:
        q = tokens(question)
        overlap = len(user & q)
        if overlap:
            score = 2 * overlap / (len(user) + len(q))
            if score > best_score:
                best, best_score = answer, score
    return best, best_score


def parse_day(text, now):
    if re.search(r"\btoday\b|\btonight\b", text):
        return DAYS[now.weekday()]
    if re.search(r"\btomorrow\b", text):
        return DAYS[(now + timedelta(days=1)).weekday()]
    m = DAY_RE.search(text)
    return next(d for d in DAYS if d.startswith(m.group(1).lower()[:3])) if m else None


def fmt_hour(h):
    return f"{h % 12 or 12}:00 {'AM' if h < 12 else 'PM'}"


# ---------- the bot ----------
class Chatbot:
    def __init__(self):
        greetings, self.faqs = load_knowledge()
        phrases = sorted(set(g.lower() for g in greetings) | set(EXTRA_GREETINGS), key=len, reverse=True)
        self.greeting_re = re.compile(r"^(?:(?:" + "|".join(map(re.escape, phrases)) + r")\b\s*)+")
        self.state = GREETING
        self.name = None
        self.last_intent = None
        self.fallbacks = 0

    def now(self):
        return datetime.now(IST)

    def start(self):
        self.state = IDENTIFY
        return (f"Hi, I'm {BOT_NAME}, the {ORG_NAME} assistant. Ask me about our hours, project "
                "submission, certificates, or type 'help' to see what I can answer.")

    def respond(self, raw):
        """Return (reply, finished)."""
        text = normalize(raw)
        if not text:
            return "I didn't catch that. Could you type your question?", False
        if EXIT_RE.match(raw):
            self.state = EXIT
            return self.goodbye(), True

        if self.state == RESOLUTION:
            if NO_RE.match(raw):
                self.state = EXIT
                return self.goodbye(), True
            self.state = IDENTIFY
            if YES_RE.match(raw) and len(text.split()) <= 2:
                return "Great, what would you like to know?", False

        m = NAME_RE.search(raw)
        if m:
            self.name = m.group(1).title()
            self.last_intent = "name"
            return self.wrap(f"Nice to meet you, {self.name}!"), False

        # strip a leading greeting ("hi, when do you open?" -> "when do you open?")
        g = self.greeting_re.match(text)
        if g:
            rest = re.sub(r"\b(there|nova|bot|team|everyone|all|sir|madam)\b", "", text[g.end():]).strip()
            if not rest:
                self.last_intent = "greeting"
                self.fallbacks = 0
                who = f" again, {self.name}" if self.name else ""
                return f"Hello{who}! How can I help you today?", False
            text = rest

        intent, conf = score_intents(text)
        day = parse_day(text, self.now())
        if self.last_intent == "hours" and day and conf < INTENT_THRESHOLD:
            intent, conf = "hours", 1.0  # follow-up such as "and on sunday?"

        faq_answer, faq_conf = match_faq(text, self.faqs)

        if intent == "hours" and conf >= INTENT_THRESHOLD:
            return self.finish("hours", self.hours_reply(text))
        if faq_answer and faq_conf >= FAQ_THRESHOLD and faq_conf > conf:
            return self.finish("faq", faq_answer)
        if intent and conf >= INTENT_THRESHOLD:
            return self.finish(intent, self.intent_reply(intent))
        if faq_answer and faq_conf >= FAQ_THRESHOLD:
            return self.finish("faq", faq_answer)
        return self.fallback(), False

    # ----- replies -----
    def intent_reply(self, intent):
        if intent == "thanks":
            return "You're welcome!"
        questions = "\n".join(f"  - {q}" for q, _ in self.faqs)
        return f"I can answer questions like:\n{questions}"

    def live_status(self, now):
        """'We're open right now.' or when we reopen."""
        today = DAYS[now.weekday()]
        span = HOURS[today]
        if span and span[0] <= now.hour < span[1]:
            return "We're open right now."
        status = "We're closed right now"
        for i in range(0 if span and now.hour < span[0] else 1, 8):
            d = DAYS[(now + timedelta(days=i)).weekday()]
            if HOURS[d]:
                when = "today" if i == 0 else d.title()
                return f"{status}; we reopen {when} at {fmt_hour(HOURS[d][0])} IST."
        return status + "."

    def hours_reply(self, text):
        now = self.now()
        day = parse_day(text, now)
        if day:
            span = HOURS[day]
            if span is None:
                reply = f"We're closed on {day.title()}s. {HOURS_SUMMARY}"
            else:
                reply = f"On {day.title()} we're open {fmt_hour(span[0])} to {fmt_hour(span[1])} IST."
            if day == DAYS[now.weekday()]:
                reply += " " + self.live_status(now)
            return reply
        return f"{HOURS_SUMMARY} {self.live_status(now)}"

    def finish(self, intent, reply):
        self.last_intent = intent
        self.fallbacks = 0
        if intent in ("thanks", "help"):
            self.state = IDENTIFY
            return reply, False
        return self.wrap(reply), False

    def wrap(self, reply):
        self.state = RESOLUTION
        return f"{reply}\nIs there anything else I can help with?"

    def fallback(self):
        self.fallbacks += 1
        if self.fallbacks >= 2:
            return ("I'm still not sure I understand. Please reach out to the program support "
                    "team directly for this one.")
        examples = " / ".join(f"'{q}'" for q, _ in self.faqs[:3])
        return f"Sorry, I didn't quite get that. You could try asking: {examples}"

    def goodbye(self):
        who = f", {self.name}" if self.name else ""
        return f"Thanks for chatting{who}! Have a great day. Goodbye!"


def main():
    bot = Chatbot()
    print(f"=== {ORG_NAME} Support ({BOT_NAME}) - type 'bye', 'exit' or 'quit' to leave ===\n")
    print(f"{BOT_NAME}: {bot.start()}")
    try:
        while True:
            reply, done = bot.respond(input("\nYou: "))
            print(f"\n{BOT_NAME}: {reply}")
            if done:
                break
    except (KeyboardInterrupt, EOFError):
        print(f"\n{BOT_NAME}: {bot.goodbye()}")


if __name__ == "__main__":
    main()