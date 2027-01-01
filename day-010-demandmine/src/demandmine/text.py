"""Text normalisation for English / Hinglish / Devanagari comments (stdlib only)."""
from __future__ import annotations
import hashlib, math, re, unicodedata
from collections import Counter

STOP = set("""the a an and or to of in on for is are was were be been it this that with as at by from
i you he she we they my your our me him her us them do does did can could will would should
hai hain tha thi ka ki ke ko se mein me par aur ya bhi nahi nahin kya kaise kab kyun kyu
please pls sir bhai bro video part make banao bana do batao bataiye samjhao explain chahiye
want need next more full detail details about how what when why which who whom whose
ek hai ho gaya kar karo karna hota hoti hoga hogi raha rahi rahe liye wala wali wale
karu karun bhar bharna diya laga lagta lagti baaki kitna kitne kitni hona padta padega dena
wala wali gaya gayi aaya aayi phir bhi sirf sir ji to toh na ne ni nhi mat abhi kabhi
kahan kaha kaun koi kuch sab har bahut zyada kam accha theek thik sahi galat
""".split())
# Hinglish synonym folding so spelling variants cluster together
SYNONYMS = {
    "paisa": "money", "paise": "money", "rupaye": "money", "rupees": "money", "rs": "money",
    "nivesh": "invest", "investing": "invest", "investment": "invest", "investments": "invest",
    "kharidna": "buy", "kharidein": "buy", "kharido": "buy", "lena": "buy", "le": "buy",
    "bechna": "sell", "becho": "sell",
    "mahina": "month", "mahine": "month", "monthly": "month", "saal": "year", "sal": "year",
    "galti": "mistake", "galat": "wrong", "samajh": "understand", "samjha": "understand",
    "shuru": "start", "shuruaat": "start", "beginner": "beginner", "beginners": "beginner",
    "taxes": "tax", "taxation": "tax",
    "cards": "card", "loans": "loan", "shares": "share", "stocks": "stock",
    "returns": "return", "profits": "profit", "losses": "loss",
    "पैसा": "money", "पैसे": "money", "निवेश": "invest", "कैसे": "how", "क्या": "what",
    "कब": "when", "क्यों": "why", "बताओ": "tell", "समझाओ": "explain", "चाहिए": "want",
    "वीडियो": "video", "बनाओ": "make", "गलती": "mistake", "शुरू": "start",
}
_TOKEN = re.compile(r"[a-z0-9\u0900-\u097f]+(?:'[a-z]+)?")

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"@[\w.]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def tokens(text: str, *, keep_stop: bool = False) -> list[str]:
    out = []
    for tok in _TOKEN.findall(normalize(text)):
        tok = SYNONYMS.get(tok, tok)
        if len(tok) < 2:
            continue
        if not keep_stop and tok in STOP:
            continue
        # light suffix stemming for English plurals/gerunds only
        if tok.isascii() and len(tok) > 5 and tok.endswith("ing"):
            tok = tok[:-3]
        elif tok.isascii() and len(tok) > 4 and tok.endswith("es"):
            tok = tok[:-2]
        elif tok.isascii() and len(tok) > 3 and tok.endswith("s"):
            tok = tok[:-1]
        out.append(SYNONYMS.get(tok, tok))
    return out

def tfidf_vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    n = len(docs)
    df: Counter[str] = Counter()
    for d in docs:
        df.update(set(d))
    vecs = []
    for d in docs:
        tf = Counter(d)
        vec = {t: (1 + math.log(c)) * (math.log((n + 1) / (df[t] + 1)) + 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vecs.append({t: v / norm for t, v in vec.items()})
    return vecs

def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())

def anon_author(author: str) -> str:
    return "viewer-" + hashlib.sha256((author or "unknown").encode()).hexdigest()[:6]
