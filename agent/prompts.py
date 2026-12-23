"""
agent/prompts.py - The instructions OUR agent gives to the model.

Design choices (learned from the first real run with Atlas-Chat-2B):
- The model never writes the whole film at once. Our code splits the work into small, precise
  questions: character NAMES, then one DESIGN per character, then per scene what we SEE and HEAR.
- A small model copies template text ("face, skin tone, in English"...). So every prompt shows a
  filled EXAMPLE from ANOTHER tale (Jha and his donkey) instead of empty placeholders.
  If the model copies the example, our reviewer detects it (agent/reviewer.py).
"""

NAMES_PROMPT = """Read the tale and list its main characters (people or animals who act or speak).
Do not include the narrator. Return ONLY JSON.

Example for another tale ("Jha sold his donkey at the souk to a rich merchant..."):
{"characters": [{"name": "Jha", "gender": "male", "age": "elderly"},
                {"name": "The rich merchant", "gender": "male", "age": "adult"}]}

age is one of: child, adult, elderly. Give each character only once."""

DESIGN_PROMPT = """You design characters for a Moroccan cartoon. Describe how {name} LOOKS in this tale.
Write in English, with precise colors. Return ONLY JSON.

Example for another character (Jha, an old wise man):
{"appearance": "thin old man, brown skin, short white beard, big kind eyes, smiling",
 "clothing": "brown wool djellaba with a pointed hood and yellow babouches",
 "signature": "always walks with a small grey donkey",
 "personality": "clever, funny, calm",
 "voice_pitch": -8,
 "voice_rate": -5}

voice_pitch: number from -20 (deep voice) to 20 (high voice). voice_rate: from -15 (slow) to 15 (fast).
Now describe {name} ({gender}, {age}). Do not copy the example."""

VISUAL_PROMPT = """You are the storyboard artist of a Moroccan cartoon. Describe what we SEE in this scene.
Write in English. Return ONLY JSON.

Example for another scene (Jha arrives at the souk with his donkey):
{"setting": "a busy souk in the morning, colorful carpets and spice stalls",
 "action": "Jha walks slowly with his grey donkey while merchants call out",
 "characters": ["jha"],
 "camera": "pan right"}

camera is one of: zoom in, zoom out, pan left, pan right.
characters: only ids from this list, the ones visible in the scene: {ids}
Now describe THIS scene. Do not copy the example."""

DARIJA_PROMPT = """نتا كاتب ديال رسوم متحركة مغربية للدراري الصغار. عاود كتب هاد المشهد بالدارجة المغربية.
Return ONLY JSON.

مثال من حكاية أخرى (جحا والحمار):
{"narration": "نهار من النهارات، خرج جحا للسوق مع الحمار ديالو باش يبيعو.",
 "narration_fr": "Un jour, Jha partit au souk avec son âne pour le vendre.",
 "dialogue": [{"speaker": "jha", "line": "شكون بغا يشري حمار زوين ورخيص؟", "line_fr": "Qui veut acheter un bel âne pas cher ?"}]}

القواعد:
- narration و line: دارجة مغربية بالحروف العربية، بحال كيهضرو الناس ف فاس. ماشي فصحى.
- ماشي أكثر من {max_words} كلمة فالمجموع.
- الهضرة (dialogue) غير إلى كان فالمشهد كلام بين «» ولا "". speaker واحد من: {ids}
- إلى ما كاينش كلام: "dialogue": []
- كتب غير داكشي اللي كاين فـ SCENE TEXT ديال هاد المشهد، بلا ما تزيد والو.
- السميات كتبهم بالضبط كيف كاينين فـ NAMES IN ARABIC LETTERS.
- ما تنقلش المثال. كتب على هاد المشهد."""

NAME_AR_PROMPT = """كتب هاد السمية بالحروف العربية، كيف كيكتبوها المغاربة. Return ONLY JSON.
مثال: Jha → {"arabic": "جحا"}"""

TITLE_PROMPT = """Translate this story title into short Moroccan Darija with Arabic letters.
Return ONLY JSON, like: {"title_darija": "جحا والحمار"}"""
