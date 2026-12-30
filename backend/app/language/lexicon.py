"""Small, reviewable Hindi/Marathi vocabulary for the offline extractor.

It is deliberately limited: words it does not know become follow-up questions,
never guesses.
"""

import re
from enum import StrEnum

from app.language.text import WORD_END, WORD_START, norm


class SkillCode(StrEnum):
    MASON = "mason"
    PLASTERER = "plasterer"
    TILER = "tiler"
    PAINTER = "painter"
    CARPENTER = "carpenter"
    PLUMBER = "plumber"
    ELECTRICIAN = "electrician"
    WELDER = "welder"
    BAR_BENDER = "bar_bender"
    HELPER = "helper"
    CLEANER = "cleaner"
    COOK = "cook"
    DRIVER = "driver"
    GARDENER = "gardener"
    SECURITY = "security"
    TAILOR = "tailor"
    OTHER = "other"


# Stems: matched at a word start so inflected endings (गवंडीकाम, पेंटिंग) still match.
SKILL_STEMS: dict[SkillCode, list[str]] = {
    SkillCode.MASON: ["राजमिस्त्री", "राज मिस्त्री", "मिस्त्री", "चिनाई", "गवंडी", "mason"],
    SkillCode.PLASTERER: ["प्लास्टर", "plaster"],
    SkillCode.TILER: ["टाइल", "टाईल", "फरशी", "लादी", "tile"],
    SkillCode.PAINTER: ["पेंटर", "पेंटिंग", "पुताई", "रंगाई", "रंगकाम", "रंगारी", "painter", "painting"],
    SkillCode.CARPENTER: ["बढ़ई", "कारपेंटर", "सुतार", "carpenter"],
    SkillCode.PLUMBER: ["प्लंबर", "प्लम्बर", "प्लंबिंग", "प्लम्बिंग", "नलसाज", "plumb"],
    SkillCode.ELECTRICIAN: ["इलेक्ट्रीशियन", "इलेक्ट्रिशियन", "वायरिंग", "वायरमन", "बिजली का काम", "electric", "wiring"],
    SkillCode.WELDER: ["वेल्डर", "वेल्डिंग", "weld"],
    SkillCode.BAR_BENDER: ["सरिया", "सळई", "स्टील फिक्स", "bar bend"],
    SkillCode.HELPER: ["हेल्पर", "बेलदार", "बेलदारी", "मज़दूरी", "हमाल", "बिगारी", "helper"],
    SkillCode.CLEANER: ["झाड़ू", "झाडू", "पोंछा", "साफ सफाई", "साफ-सफाई", "साफसफाई", "धुणीभांडी", "धुणी भांडी", "घरकाम"],
    SkillCode.COOK: ["खाना बना", "रसोइया", "रसोई का काम", "स्वयंपाक", "जेवण बनव", "cook"],
    SkillCode.DRIVER: ["ड्राइवर", "ड्राइविंग", "ड्रायव्हर", "ड्रायव्हिंग", "गाड़ी चला", "गाडी चालव", "driver", "driving"],
    SkillCode.GARDENER: ["माली", "बागवानी", "माळी", "बागकाम"],
    SkillCode.SECURITY: ["सिक्योरिटी", "सिक्युरिटी", "चौकीदार", "वॉचमैन", "वॉचमन", "सुरक्षा रक्षक",
                         "watchman", "security guard"],
    SkillCode.TAILOR: ["सिलाई", "दर्जी", "शिलाई", "शिवणकाम", "शिंपी", "tailor"],
}

# Canonical spelling -> stems including Marathi oblique forms (पुण्यात, ठाण्यात).
PLACE_STEMS: dict[str, list[str]] = {
    "मुंबई": ["मुंबई", "मुम्बई", "mumbai"],
    "नवी मुंबई": ["नवी मुंबई", "navi mumbai"],
    "ठाणे": ["ठाणे", "ठाण्या", "थाने", "thane"],
    "पुणे": ["पुणे", "पुण्या", "pune"],
    "नाशिक": ["नाशिक", "नासिक", "nashik"],
    "नागपुर": ["नागपुर", "नागपूर", "nagpur"],
    "औरंगाबाद": ["औरंगाबाद"],
    "छत्रपती संभाजीनगर": ["छत्रपती संभाजीनगर", "संभाजीनगर"],
    "कल्याण": ["कल्याण", "kalyan"],
    "डोंबिवली": ["डोंबिवली"],
    "पनवेल": ["पनवेल", "panvel"],
    "वसई": ["वसई"],
    "विरार": ["विरार"],
    "भिवंडी": ["भिवंडी"],
    "अंधेरी": ["अंधेरी", "andheri"],
    "घाटकोपर": ["घाटकोपर"],
    "कुर्ला": ["कुर्ला", "कुर्ल्या"],
    "धारावी": ["धारावी"],
    "दादर": ["दादर"],
    "बांद्रा": ["बांद्रा", "वांद्रे", "वांद्र्या"],
    "मालाड": ["मालाड", "मलाड"],
    "बोरीवली": ["बोरीवली", "बोरिवली"],
    "कोल्हापूर": ["कोल्हापूर", "कोल्हापुर"],
    "सोलापूर": ["सोलापूर", "सोलापुर"],
}


def _stem_pattern(stems: list[str]) -> re.Pattern[str]:
    longest_first = sorted({norm(s) for s in stems}, key=len, reverse=True)
    return re.compile(WORD_START + "(?:" + "|".join(map(re.escape, longest_first)) + ")")


def _words(*words: str) -> re.Pattern[str]:
    return re.compile(WORD_START + "(?:" + "|".join(re.escape(norm(w)) for w in words) + ")")


SKILL_PATTERNS = {code: _stem_pattern(stems) for code, stems in SKILL_STEMS.items()}
PLACE_PATTERNS = {place: _stem_pattern(stems) for place, stems in PLACE_STEMS.items()}

NEGATION = re.compile(WORD_START + "(?:" + "|".join(map(norm, ("नहीं", "नही", "नाही", "नाहीत", "not"))) + ")" + WORD_END)
YEARS = _words("साल", "वर्ष", "बरस", "year")
MONTHS = _words("महीन", "महिन", "month")
RUPEES = _words("रुपय", "रुपए", "रुपये", "रूपय", "रुपैय", "₹", "rupee", "rs")
AGE = _words("उम्र", "उमर", "वय", "वयाच", "का हूं", "की हूं", "age", "old")
DAILY = _words("रोज", "दररोज", "दिन", "दिहाड़ी", "दिवस", "दिवसा", "हजेरी", "हाजिरी", "daily", "per day")
MONTHLY = _words("महीन", "महिन", "पगार महिन", "month")
NAME = re.compile(
    WORD_START
    + "(?:" + "|".join(map(norm, ("मेरा नाम", "माझं नाव", "माझे नाव", "माझ नाव", "my name is"))) + r")\s+(.+)$"
)
NAME_STOP = {norm(w) for w in ("है", "हैं", "आहे", "और", "आणि", "मैं", "मी", "is")}
