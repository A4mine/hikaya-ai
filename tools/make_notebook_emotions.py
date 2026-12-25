"""tools/make_notebook_emotions.py - writes notebooks/Hikaya_Modele_Emotions.ipynb:
the training of OUR emotion model, step by step, on Colab (no GPU and no key needed)."""
import json
from pathlib import Path

CELLS = []
md = lambda text: CELLS.append({"cell_type": "markdown", "metadata": {}, "source": text.strip().splitlines(True)})  # noqa: E731
code = lambda text: CELLS.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],  # noqa: E731
                                  "source": text.strip().splitlines(True)})

md("""
# Hikaya AI : notre modèle d'émotions en darija
Hikaya AI transforme un conte marocain en dessin animé. Pour chaque scène, l'agent doit connaître l'émotion : **neutre, joie, tristesse, colère ou surprise**.
Ce notebook entraîne **notre propre modèle**, à partir de zéro, sur des phrases en darija marocaine.

- **Modèle** : régression logistique multiclasse (softmax), écrite avec NumPy et SciPy, sur des n-grammes de lettres et des mots pondérés par TF-IDF.
- **Données** : BRIGHTER, partie arabe marocain (`ary`), phrases étiquetées par des personnes, licence CC-BY 4.0.
- **Matériel** : le processeur suffit, sans GPU et sans clé API.

*Exécution > Tout exécuter*
""")
md("## 1. Le code du projet")
code("""
import os
os.chdir('/content')
if not os.path.exists('hikaya-ai'):
    !git clone -q https://github.com/A4mine/hikaya-ai.git
os.chdir('/content/hikaya-ai')
!git pull -q
print(open('agent/emotion_model.py', encoding='utf-8').read())
""")
md("## 2. Les données\nTrois parties séparées : `train` pour apprendre, `dev` pour choisir les réglages, `test` pour mesurer une seule fois à la fin.")
code("""
import urllib.request
import pandas as pd
os.makedirs('training/data', exist_ok=True)
URL = 'https://huggingface.co/datasets/brighter-dataset/BRIGHTER-emotion-categories/resolve/main/ary/{}-00000-of-00001.parquet'
parts = {}
for name in ('train', 'dev', 'test'):
    urllib.request.urlretrieve(URL.format(name), f'training/data/{name}.parquet')
    parts[name] = pd.read_parquet(f'training/data/{name}.parquet')
    print(name, len(parts[name]), 'phrases')
pd.DataFrame({n: p[['joy', 'sadness', 'anger', 'disgust', 'surprise', 'fear']].sum() for n, p in parts.items()})   # phrases par émotion
""")
md("""
## 3. L'entraînement
Le programme essaie 8 réglages. Pour chacun, il apprend sur `train` et se vérifie sur `dev`. Le meilleur est gardé, puis testé sur des phrases jamais vues.
""")
code("""
%%time
!python training/train_emotion.py > training/log.txt 2>&1
!grep strength training/log.txt | head -8
""")
md("## 4. Le résultat sur le test")
code("""
import json
results = json.load(open('training/results.json'))
names = {'always_neutral': 'Toujours « neutre »', 'our_rules': 'Notre dictionnaire de mots', 'our_model': 'Notre modèle entraîné', 'rules_then_model': 'Dictionnaire, puis modèle'}
table = pd.DataFrame({names[k]: {'Exactitude (%)': 100 * v['accuracy'], 'Macro F1 (%)': 100 * v['macro_f1']} for k, v in results['test'].items()}).T.round(1)
display(table)
ax = table['Exactitude (%)'].plot.barh(color=['#c9bda9', '#d9a441', '#2f7d5b', '#5b8fb0'], figsize=(7, 2.6), xlim=(0, 100), title='Exactitude sur le test (%)')
ax.invert_yaxis(); ax.bar_label(ax.containers[0], padding=4); ax.spines[['top', 'right']].set_visible(False)
""")
md("""
### Où le modèle se trompe
Chaque ligne est la vraie émotion, chaque colonne la réponse du modèle.
""")
code("""
fr = ['neutre', 'joie', 'tristesse', 'colère', 'surprise']
pd.DataFrame(results['test_confusion_model'].values(), index=[f'vrai : {n}' for n in fr], columns=fr)
""")
md("## 5. Exemples du test\nPour chaque émotion : **une phrase réussie et une phrase ratée**. Ce choix montre les deux cas, il ne donne pas l'exactitude (voir le tableau 4). Les phrases sur la politique et la religion sont écartées de l'affichage seulement.")
code("""
import importlib, re, sys
sys.path[:0] = ['.', 'training']
import agent.emotion_model as em, train_emotion as T
importlib.reload(em)
nom = dict(zip(em.LABELS, fr))
seen = set(parts['train'].text) | set(parts['dev'].text)
hide = re.compile('ملك|محمد|حكوم|وزير|رئيس|برلمان|انتخاب|حزب|صحرا|جزائر|اسرائيل|إسرائيل|فلسطين|الله|اسلام|إسلام|دين|مثلي|متظاهر|اعتقال|جنس|قتل|إرهاب|داعش|سجن|سجين|وفاة|user|http')
rows = {}
for _, row in parts['test'].sample(frac=1, random_state=1).iterrows():
    if row.text in seen or hide.search(row.text) or not 15 < len(row.text) < 70 or not re.search('[\u0621-\u064a]{3}', row.text):
        continue
    (answer, sure), truth = em.predict(row.text), T.label(row)
    rows.setdefault((em.LABELS.index(truth), answer != truth), {'phrase': row.text, 'vraie émotion': nom[truth], 'modèle': nom[answer], 'confiance (%)': round(100 * sure), 'juste': 'oui' if answer == truth else 'non'})
pd.DataFrame([rows[k] for k in sorted(rows)])
""")
md("## 6. Essayer une phrase\nÉcrire une phrase en darija, puis exécuter la cellule.")
code("""
phrase = 'مبارك عواشركم' #@param {type:"string"}
emotion, confiance = em.predict(phrase)
print(nom[emotion], f'({100 * confiance:.0f} %)')
""")
md("""
## Limites
- Le corpus est petit et ne vient pas de contes : le modèle se trompe encore souvent.
- Dans le film, le dictionnaire répond d'abord. Le modèle répond seulement si le dictionnaire ne trouve rien et si sa confiance atteint 35 %.
- Prochaine étape : ajouter des phrases de contes, étiquetées par nous.

**Source des données** : BRIGHTER, *brighter-dataset/BRIGHTER-emotion-categories*, Hugging Face, CC-BY 4.0.
""")

if __name__ == "__main__":
    for i, c in enumerate(CELLS):
        c["id"] = f"emotion{i:02d}"
    out = Path(__file__).resolve().parents[1] / "notebooks" / "Hikaya_Modele_Emotions.ipynb"
    out.write_text(json.dumps({"nbformat": 4, "nbformat_minor": 5, "cells": CELLS, "metadata": {
        "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"},
        "colab": {"provenance": []}}}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out)
