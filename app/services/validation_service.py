import re
from datetime import date

from langsmith import traceable

from app.core.config import PROVIDER, tomorrow
from app.schemas.extraction import Details, Window
from app.services import llm_service

APPLIANCES = {
    "refrigerator": r"fridge|refrigerator|फ्रिज|फ्रिज़",
    "washing machine": r"washing machine|washer|वॉशिंग|वाशिंग",
    "air conditioner": r"\bac\b|air conditioner|एसी",
    "microwave": r"microwave|माइक्रोवेव",
    "water purifier": r"purifier|\bro\b|प्यूरीफायर",
    "unsupported": r"\btv\b|television|geys?er|laptop|dishwasher|टेलीविजन|car engine",
}
PROBLEMS = {
    "Not cooling": r"not cooling|no cooling|cooling (?:nahi|nahin|band)|ठंडा नहीं|कूलिंग नहीं|thanda nahi",
    "Leaking": r"leak|टपक|रिस रहा|pani gir",
    "Not spinning": r"not spinning|spin nahi|घूम नहीं",
    "Not heating": r"not heating|heat nahi|गरम नहीं",
    "Not working": r"not working|broken|kaam nahi|चल नहीं|काम नहीं",
    "Noisy": r"noisy|noise|आवाज़|awaaz",
    "Not draining": r"not draining|drain nahi",
}
OPT = r"do not call|don['’]?t call|stop calling|never call|no more calls|call mat|फोन मत|कॉल मत|कॉल न करें|dobara phone mat|फ़ोन मत|कॉल नहीं|phone mat|stop contacting|do not contact|call nahi karna"
DANGER = r"burning|smoke|spark|gas leak|electric shock|fire\b|urgent|जलने|धुआ|चिंगारी|जल रहा|jalne|jal raha|dhu[aã]|jaldi emergency|kar[a]?nt|करंट|चिंगार|short circuit"
CANCEL = r"\bcancel(?:led)?\b|रद्द|कैंसल|cancel karo"
MOVE = r"reschedule|move (?:my |the )?(?:visit|appointment)|change (?:the )?time|बदल|time badal"
AWAY = r"not (?:be |at )?home|won['’]?t be home|not available|ghar (?:par )?nahi|घर पर नहीं"
VAGUE = r"after lunch|maybe|sometime|anytime|कभी|दोपहर के बाद|शायद|shayad"
RANGE = re.compile(
    r"(?<!\d)(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*(?:-|–|to|se|से|until)\s*(\d{1,2})(?::(\d\d))?\s*(am|pm)?(?!\d)",
    re.IGNORECASE,
)


def signals(text):
    t = " ".join(text.lower().replace("’", "'").split())
    opt = bool(re.search(OPT, t))
    cancel = bool(re.search(CANCEL, t))
    move = bool(re.search(MOVE, t))
    # A mentioned, conditional or negated action is not consent to release a slot.
    action_words = re.sub(OPT, "", t)
    uncertain = re.search(
        r"\b(?:don't|dont|not|never|no|cannot|can't|shouldn't|wouldn't)\s+"
        r"(?:(?:want|wish|need|like|to|you|please|ever|be)\s+){0,5}(?:cancel|reschedule|move|change)\b"
        r"|\b(?:if|maybe|might|thinking|whether|how to|can i|could i|mat|nahi|nahin)\b|मत|नहीं|न करें",
        action_words,
    )
    intent = "unknown"
    if ((cancel or move) and uncertain) or (cancel and (move or re.search(r"\bconfirm\b", t))):
        intent = "unclear"
    elif cancel:
        intent = "cancel"
    elif move:
        intent = "reschedule"
    elif re.search(AWAY, t):
        intent = "unclear"
    elif re.search(r"confirm|पक्का|पुष्टि|pakka", t):
        intent = "confirm"
    return opt, bool(re.search(DANGER, t)), intent


def parse_window(t):
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", t)
    t = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", t)
    try:
        specific = date.fromisoformat(dates[0]) if len(dates) == 1 else None
    except ValueError:
        return Window(is_ambiguous=True)
    if len(dates) > 1 or re.search(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", t):
        return Window(is_ambiguous=True)
    matches = RANGE.findall(t)
    if re.search(VAGUE, t) or len(matches) > 1:
        return Window(is_ambiguous=True)
    if not matches:
        return Window(date=specific, is_ambiguous=True) if specific else None
    h, m, p, j, n, q = matches[0]
    a, b = int(h), int(j)
    afternoon = bool(re.search("evening|afternoon|शाम|दोपहर|shaam|dopahar", t))
    if q == "pm" and not p and a <= int(j) and b < 12:
        p = "pm"

    def hour(h, period):
        if period:
            if not 1 <= h <= 12:
                return 99
            return h % 12 + (12 if period == "pm" else 0)
        return h + 12 if afternoon and h < 12 else h

    a, b = hour(a, p), hour(b, q)
    if max(a, b) > 23 or max(int(m or 0), int(n or 0)) > 59:
        return Window(is_ambiguous=True)
    return Window(date=specific, start=f"{a:02}:{m or '00'}", end=f"{b:02}:{n or '00'}")


def local(text):
    t = text.lower()
    opt, urgent, intent = signals(t)
    d = Details(intent=intent, do_not_call=opt)
    if re.search("[ऀ-ॿ]", t):
        d.language = "hi"
    elif re.search(r"\b(mera|hai|nahi|paas|baje|karo|mat|kal|ghar|subah|aa jana)\b", t):
        d.language = (
            "hinglish"
            if re.search("near |please|not |confirm|reschedule|leaking", t)
            else "hi-Latn"
        )
    d.appliance = next((k for k, v in APPLIANCES.items() if re.search(v, t)), None)
    d.problem = next((k for k, v in PROBLEMS.items() if re.search(v, t)), None)
    lm = re.search(
        r"(?:\bnear |opposite |next to |landmark[: ]+)([^,;.\n]+?)(?=\s+(?:at |from |tomorrow|kal |\d)|[,;.\n]|$)",
        text,
        re.IGNORECASE,
    )
    indian = re.search(
        r"(?:^|[,;.]|\bghar |घर )\s*(?:ghar |घर )?([^,;.]{1,45}?)\s+(?:ke paas|ke pas|के पास|के सामने)",
        text,
        re.IGNORECASE,
    )
    if lm:
        d.landmark = lm.group(0).strip()
    elif indian:
        d.landmark = "Near " + indian[1].strip()
    d.preferred_time = parse_window(t) or Window()
    if urgent:
        d.urgency = "urgent"
        d.safety_flags = ["urgent report"]
        d.problem = d.problem or text
    if opt and intent != "cancel":
        d.intent = "opt_out"
    return d


@traceable(name="extract and validate")
def extract(text, previous=None, intent="unknown"):
    facts = local(text)
    use_model = PROVIDER == "groq" and not (facts.do_not_call or facts.urgency == "urgent")
    d = llm_service.model_details(text) if use_model else facts
    if use_model:
        for field in ("appliance", "problem", "landmark"):
            if getattr(facts, field):
                setattr(d, field, getattr(facts, field))
        if facts.intent != "unknown":
            d.intent = facts.intent
        # A model-suggested window is never permission to move a booking.
        d.preferred_time = facts.preferred_time
        if d.landmark and not facts.landmark and d.landmark.lower() not in text.lower():
            d.landmark = None
        if d.intent == "opt_out":
            d.do_not_call = True
    old = Details.model_validate(previous or {})
    if d.intent == "unknown":
        d.intent = intent if intent != "unknown" else old.intent
    for k in ("problem", "landmark", "appliance"):
        if not getattr(d, k):
            setattr(d, k, getattr(old, k))
    w = d.preferred_time
    if not (w.start or w.end or w.is_ambiguous) and facts.intent != "reschedule":
        w = d.preferred_time = old.preferred_time
    if w.start and w.end and w.start >= w.end:
        w.is_ambiguous = True
    if (w.date and w.date != tomorrow()) or re.search(
        r"today|next week|day after tomorrow|परसों|आज|next (?:mon|tue|wed|thu|fri|sat|sun)",
        text.lower(),
    ):
        w.is_ambiguous = True
    if d.urgency == "urgent" or d.safety_flags:
        d.urgency = "urgent"
        d.requires_human = True
        d.handoff_reason = "Urgent appliance report. Immediate human review required."
    elif d.appliance and d.appliance not in APPLIANCES.keys() - {"unsupported"}:
        d.requires_human = True
        d.handoff_reason = "Unsupported appliance requires human review."
    d.missing_fields = []
    if d.intent not in {"cancel", "opt_out"}:
        d.missing_fields = [f for f in ("problem", "landmark") if not getattr(d, f)]
        if w.is_ambiguous or not (w.start and w.end):
            d.missing_fields.append("preferred_time")
    return d
