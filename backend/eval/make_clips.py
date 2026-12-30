"""Writes eval/clips.jsonl. Edit here, not in the output. Usage: python eval/make_clips.py

Scripts are invented. Expected values are what a careful listener would write down.
null means the speaker did not state it clearly enough to record.
"""

import json
from pathlib import Path

# id, language, what it tests, script, skills, experience_months, location, daily_wage_paise
CLIPS = [
    ("hi-01", "hi", "plain", "मेरा नाम इमरान है। मैं आठ साल से टाइल्स लगाने का काम करता हूँ। मैं भिवंडी में काम करता हूँ। दिन के नौ सौ रुपये मिलते हैं।", ["tiler"], 96, "भिवंडी", 90000),
    ("hi-02", "hi", "age beside experience", "मैं गीता हूँ, मेरी उम्र बयालीस साल है। घरों में झाड़ू पोंछा करती हूँ, ग्यारह साल हो गए। मलाड में काम है।", ["cleaner"], 132, "मालाड", None),
    ("hi-03", "hi", "monthly pay only", "मैं कुर्ला में चौकीदार हूँ। तीन साल से यही काम है। महीने के बारह हज़ार रुपये मिलते हैं।", ["security"], 36, "कुर्ला", None),
    ("hi-04", "hi", "refused skill", "मैं पंद्रह साल से बढ़ई का काम कर रहा हूँ। पेंटिंग नहीं आती। कल्याण में रहता हूँ। रोज़ हज़ार रुपये लेता हूँ।", ["carpenter"], 180, "कल्याण", 100000),
    ("hi-05", "hi", "code-mixed", "मैं electrician हूँ, wiring और fitting का काम करता हूँ। पाँच साल का experience है। Andheri side में काम करता हूँ। Daily आठ सौ रुपये।", ["electrician"], 60, "अंधेरी", 80000),
    ("hi-06", "hi", "unknown town, months", "मैं छह महीने से वेल्डिंग कर रहा हूँ। मैं बदलापुर में काम करता हूँ। एक दिन का साढ़े छह सौ रुपये मिलता है।", ["welder"], 6, "बदलापुर", 65000),
    ("hi-07", "hi", "relative's trade, range", "मेरे पिताजी मिस्त्री थे। मैं सरिया का काम करता हूँ, सात आठ साल से। पनवेल में काम चल रहा है।", ["bar_bender"], 96, "पनवेल", None),
    ("mr-01", "mr", "plain", "माझं नाव दत्ता आहे. मी बारा वर्षांपासून सुतारकाम करतो. मी कल्याणमध्ये काम करतो. दिवसाला हजार रुपये मिळतात.", ["carpenter"], 144, "कल्याण", 100000),
    ("mr-02", "mr", "age beside experience", "मी लता, माझं वय अडतीस आहे. मी नऊ वर्षांपासून स्वयंपाकाचं काम करते. दादरला काम करते.", ["cook"], 108, "दादर", None),
    ("mr-03", "mr", "monthly pay only", "मी वॉचमन आहे, चार वर्षं झाली. ठाण्यात काम करतो. महिन्याला अकरा हजार रुपये पगार आहे.", ["security"], 48, "ठाणे", None),
    ("mr-04", "mr", "refused skill", "मी प्लंबिंगचं काम करतो, वायरिंग येत नाही. सहा वर्षांचा अनुभव आहे. पुण्यात राहतो. रोज साडेआठशे रुपये घेतो.", ["plumber"], 72, "पुणे", 85000),
    ("mr-05", "mr", "code-mixed", "मी driver आहे, truck चालवतो. दहा वर्षं driving करतोय. नवी मुंबईत असतो. Per day बाराशे रुपये.", ["driver"], 120, "नवी मुंबई", 120000),
    ("mr-06", "mr", "unknown town, mixed length", "मी दीड वर्षापासून बिगारी काम करतोय. मी अंबरनाथला काम करतो. रोजचे सहाशे रुपये मिळतात.", ["helper"], 18, "अंबरनाथ", 60000),
    ("mr-07", "mr", "relative's trade, vague", "माझा भाऊ पेंटर आहे. मी गवंडीकाम करतो, बरीच वर्षं झाली. नाशिकला काम करतो.", ["mason"], None, "नाशिक", None),
]

if __name__ == "__main__":
    lines = [json.dumps({
        "id": i, "language": lang, "tests": tests, "source": "acted", "transcript": said,
        "expected": {"skills": skills, "experience_months": months, "location": place, "daily_wage_paise": wage},
        "reviewed_by": None,
    }, ensure_ascii=False) for i, lang, tests, said, skills, months, place, wage in CLIPS]
    Path(__file__).with_name("clips.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
