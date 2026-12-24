"""
agent/darija_words.py - OUR small Darija dictionary: from the words of ANY tale to a place, a pose, an emotion, a role.

Darija has no fixed spelling and glues small words together (فالغابة، للسوق، وكيبكي). So the code:
  1. normalises the letters (no diacritics, أ/إ/آ -> ا, ة -> ه, ى -> ا)
  2. takes off what is glued before and after the word, then looks for the word itself.
A word with a negation (ما خافش) does not count.
"""
import re

# ------------------------------------------------------------------ places (one drawing in assets/decors for each)
PLACES = {
    "shop": "حانوت دكان متجر",
    "house": "دار دويره بيت كوزينه غرفه صطح سطح مراح",
    "souk": "سوق سويقه مدينه زنقه درب رحبه حومه فندق ساحه",
    "forest": "غابه عرصه جنان شجره شجر واد نهر غار",
    "village": "دوار قريه جبل فدان حقل بير طريق قبيله زريبه مرعا ضيعه",
    "palace": "قصر سلطان ملك",
    "desert": "صحرا صحراء رمله رمال واحه خيمه",
    "sea": "بحر شط مرسا فلوكه مركب جزيره",
}
PLACE_OF = {word: place for place, words in PLACES.items() for word in words.split()}
INSIDE = {"في", "ف", "وسط", "داخل", "فوسط", "لوسط", "عند", "لعند", "قدام", "فوق", "تحت"}
PEOPLE_PLACES = {"سلطان", "ملك"}                              # "in front of the sultan" = in his palace

# ------------------------------------------------------------------ verbs and feelings
POSES = {
    "point": "غوت عيط صرخ ورا شار هدد امر حكم",
    "sit": "بكا جلس كلس گلس نعس عيا تعب مرض مريض",
    "pick_up": "قسم طاح خبا هز لقا حفر جمع حط سرق دفن فتح صيد صطاد زرع",
    "surprise": "دهشه دهش تعجب تخلع خاف خلعه بهت صدم تفاجا",
    "talk": "تبسم ضحك هضر حكا طلب سول شرح غنا فرح فرحان جاوب",
}
EMOTIONS = {
    "sad": "بكا حزن حزين حشم ندم ضاع مات مرض مريض مسكين دموع تشكا خسر تقهر مهموم مغبون",
    "angry": "فقصه تفقص كذوب كذاب معصب تعصب غضب غضبان سرق غش ظلم ضرب شفار زعف تزعف شتم تدابز هدد",
    "happy": "تبسم ضحك ضحكه فرح فرحان فرحه عرس غنا شطح سعيد ربح نجح زغرت مبروك تهنا حتافل",
    "surprised": "دهشه دهش تعجب عجب عجيب تخلع خلعه خاف خوف مخلوع بهت صدم تفاجا كيلمعو غريب ترعد",
}
ENTER = "مشا جا خرج وصل رجع قرب داز"
EXIT = "هرب"
GO_IN = "دخل"

# ------------------------------------------------------------------ roles of other tales -> (gender, age)
ROLES = {
    "السلطان": ("male", "adult"), "الملك": ("male", "adult"), "الوزير": ("male", "adult"), "القاضي": ("male", "adult"),
    "الراعي": ("male", "child"), "الحطاب": ("male", "adult"), "الصياد": ("male", "adult"), "التاجر": ("male", "adult"),
    "الفقيه": ("male", "adult"), "الجار": ("male", "adult"), "الشيخ": ("male", "adult"), "الغول": ("male", "adult"),
    "الشفار": ("male", "adult"), "الأمير": ("male", "child"), "جحا": ("male", "child"), "علي بابا": ("male", "adult"),
    "الغولة": ("female", "adult"), "العجوزة": ("female", "adult"), "الجدة": ("female", "adult"), "السلطانة": ("female", "adult"),
    "الأميرة": ("female", "adult"), "الجارة": ("female", "adult"), "عيشة قنديشة": ("female", "adult"),
    "القنفود": ("male", "child"), "الذيب": ("male", "adult"), "السبع": ("male", "adult"), "الأرنب": ("male", "child"),
}
COMMON = {"الراجل": ("male", "adult"), "المرا": ("female", "adult"), "الولد": ("male", "child"), "البنت": ("female", "adult")}
FEMALE = {"لالة", "لالا", "الحاجة", "بنت", "أم", "مرات", "عيشة", "فاطمة", "خديجة", "مريم", "زهرة", "قنديشة"}

BEFORE = ["", "كي", "كت", "كن", "ك", "تي", "ت", "ي", "ن", "غي", "غت", "غ", "ال", "بال", "ب", "فال", "لل", "ل"]
AFTER = {"", "ت", "ات", "و", "ا", "ه", "ها", "هم", "ني", "ك", "نا", "لو", "ليه", "ليها", "ليهم", "وه", "وها", "ين", "اتو", "اتها"}
AFTER_WEAK = {"ا", "ات", "ي", "او", "يو", "يت", "اه", "اها", "اتو", "اتها", "اوه", "ينا"}      # بكا: بكات، كيبكي، بكاو


def normal(text: str) -> str:
    text = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", text)
    return text.translate(str.maketrans("أإآٱىةؤئ", "ااااا" + "هوي"))


def tokens(text: str) -> list:
    return re.findall(r"[\u0621-\u06D3]+", normal(text))


def _forms(token: str):
    """The token, and without a glued و / ف."""
    yield token
    if token[0] in "وف" and len(token) > 3:
        yield token[1:]


def _is(token: str, words: set) -> bool:
    for form in _forms(token):
        for b in BEFORE:
            if not form.startswith(b):
                continue
            rest = form[len(b):]
            for w in words:
                if w.endswith("ا") and len(w) > 2:
                    if rest.startswith(w[:-1]) and rest[len(w) - 1:] in AFTER_WEAK:
                        return True
                elif rest.startswith(w) and rest[len(w):] in AFTER:
                    return True
                elif w.endswith("ه") and rest.startswith(w[:-1] + "ت") and rest[len(w):] in AFTER:      # فرحتو
                    return True
    return False


def find(text: str, words: str) -> list:
    """Positions of the words of the list in the text (without the negated ones)."""
    wanted, toks = set(words.split()), tokens(text)
    return [i for i, t in enumerate(toks)
            if _is(t, wanted) and not (t.endswith("ش") and "ما" in toks[max(0, i - 2):i])]


def best(text: str, table: dict, default: str) -> str:
    """The entry of the table with the most words in the text (equal: the one said last)."""
    scores = {k: find(text, words) for k, words in table.items()}
    k = max(scores, key=lambda k: (len(scores[k]), scores[k][-1] if scores[k] else -1))
    return k if scores[k] else default


def place_of(text: str) -> tuple:
    """(place, sure). sure = the text says "in / to" this place, not only its name."""
    named, inside = None, None
    toks = tokens(text)
    for i, token in enumerate(toks):
        for form in [token] + ([token[1:]] if token[0] == "و" else []):
            hit = next(((pre, form[len(pre):len(form) - len(suf)]) for pre in ("فال", "لل", "بال", "ال", "ف", "ل", "ب", "")
                        for suf in ("", "و", "ه", "ها", "هم", "ي", "ك", "نا")
                        if form.startswith(pre) and form.endswith(suf) and form[len(pre):len(form) - len(suf)] in PLACE_OF), None)
            if hit:
                break
        if not hit:
            continue
        pre, word = hit
        previous = toks[i - 1] if i else ""
        if previous in ("واحد", "واحده", "هاد", "ديك", "داك") and i > 1:
            previous = toks[i - 2]
        started = i and toks[i - 1] in ("فواحد", "لواحد", "فهاد", "لهاد", "فديك", "فداك", "لديك", "لداك")
        into = started or pre in ("فال", "لل", "ف", "ل") or previous in INSIDE
        if word in PEOPLE_PLACES and (previous not in INSIDE and pre != "لل" or previous == "من"):
            continue
        place = PLACE_OF[word]
        if place == "shop" and (previous == "قدام" or previous == "من"):           # in front of / out of the shop
            place, into = "souk", True
        elif previous in ("من", "حدا", "بحال", "ديال") and not (previous == "ديال" and place != "house"):
            continue
        if pre == "" and not into:                                      # دار = also "he did", بير...: too vague
            continue
        if into:
            inside = place
        else:
            named = place
    return (inside, True) if inside else (named, False)
