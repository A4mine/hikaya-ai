# Hikaya AI

Hikaya AI transforme un conte écrit en darija en dessin animé, avec les mêmes personnages du début à la fin et des voix marocaines.

![Image du film](docs/img/film_souk.jpg)

**Essayer en ligne : [hikaya-ai.streamlit.app](https://hikaya-ai.streamlit.app)**. Rien à installer. Le site peut mettre un moment à se réveiller.

Projet du Master Multimedia Engineering, Université Ibn Tofaïl. Auteurs : **Amine Drissi Meliani** et **Mohamed Borkali**.

## Beaucoup de contes, pas un seul

- L'interface est en arabe et en français (un bouton change la langue). Les contes sont toujours en darija, en lettres arabes.
- À partir d'une idée, l'agent écrit un nouveau conte et donne les rôles (sultan, pêcheur, ghoula, Jha...) à nos personnages.
- Six personnages : Hdidan, Lalla Zineb, Si Bouchaib, la Ghoula, le Sultan et l'Ajouza. Leurs vêtements viennent du folklore marocain. Les images de base ont été créées avec Google Flow (Nano Banana) ; notre code les découpe (`tools/cut_generated.py`) et les anime.
- Huit décors, dessinés par notre code (`tools/make_decors.py`) : souk, maison, boutique, forêt, village, palais, désert, mer.
- `agent/darija_words.py` : notre petit dictionnaire darija, pour trouver le lieu, la pose et l'émotion dans n'importe quel conte.

## Lancer l'interface sur PC (Windows)

1. Installer [Python 3.12](https://www.python.org/downloads/) en cochant « Add Python to PATH ».
2. Double-cliquer sur `lancer_interface.bat`. La première fois, il installe les bibliothèques.
3. Écrire une idée en une ou deux phrases, ou choisir « Un conte complet » et coller un conte en darija.
4. Cliquer sur « Créer le film ».

Pour les voix de Gemini, copier `.env.example` en `.env` et y mettre une clé gratuite (`GEMINI_API_KEY`, sur [aistudio.google.com/apikey](https://aistudio.google.com/apikey)). Sans clé, ou si la limite gratuite du jour est atteinte, tout le film est fait avec edge-tts.

Le conte écrit à partir d'une idée demande cette clé, ou un modèle local avec Ollama.

Une connexion Internet est nécessaire pour les voix. Aucun GPU n'est nécessaire : sur PC, des règles remplacent le modèle de langue.

![Interface](docs/img/ui_accueil.jpg)

![Film et scènes](docs/img/ui_film.jpg)

En ligne de commande :

```
pip install -r requirements.txt
python run_cli.py stories/demo_court.txt
```

## Créer le film avec Atlas-Chat sur Google Colab

Le notebook `notebooks/Hikaya_Colab_Final.ipynb` lance le même code avec le modèle Atlas-Chat-9B sur un GPU T4 gratuit. Les étapes et les erreurs fréquentes sont dans [COLAB_GUIDE.md](COLAB_GUIDE.md). Si le modèle n'est pas sur Drive, il est téléchargé (5,8 Go).

## Comment ça marche

![Architecture](docs/img/architecture.png)

| Étape | Code | Résultat |
|---|---|---|
| Idée vers conte (facultatif) | `agent/tale_writer.py` | un conte en darija |
| Personnages et scènes | `agent/characters.py`, `agent/story_agent.py` | `characters.json`, `scenes.json` |
| Agent réalisateur | `agent/director_agent.py` | `director_report.json` |
| Voix | `generation/voices.py`, `generation/gemini_voices.py` | `voices/*.mp3` |
| Animation et montage | `generation/cutout/` | `final_cutout.mp4` |

Pour chaque scène, Atlas-Chat choisit le décor, les poses et l'émotion dans des listes fermées. Notre code vérifie la réponse et redemande si elle est mauvaise. Après deux échecs, nos règles décident. Le texte d'un conte collé n'est jamais modifié.

### Notre modèle d'émotions

`agent/emotion_model.py` reconnaît l'émotion d'une phrase en darija (neutre, joie, tristesse, colère, surprise). Nous l'avons entraîné à partir de zéro : régression softmax sur des morceaux de mots, sans GPU. Sur 1624 phrases jamais vues, il a 48,3 % de bonnes réponses, contre 31,7 % pour notre dictionnaire seul. Dans le film, le dictionnaire répond d'abord ; le modèle répond quand le dictionnaire ne trouve rien et que sa confiance atteint 35 %. L'entraînement complet est dans `notebooks/Hikaya_Modele_Emotions.ipynb`. Données : [BRIGHTER](https://huggingface.co/datasets/brighter-dataset/BRIGHTER-emotion-categories), partie `ary`, CC-BY 4.0.

Les images sont dessinées par plusieurs programmes en même temps (`RENDER_WORKERS`). Sur un PC à 8 cœurs logiques, l'animation d'un film de 2 min 46 prend environ 1 minute, sans compter les voix.

## Externe et travail personnel

| Externe | Notre travail |
|---|---|
| Voix : Gemini TTS (API Google), edge-tts en secours | Choix des voix, du ton, découpage des répliques |
| Conte à partir d'une idée : Gemini | Contrôle du conte et corrections |
| Modèle ouvert Atlas-Chat-9B, avec Ollama | Contrôle, corrections et règles de secours |
| Bibliothèques : FFmpeg, Pillow, NumPy, FastAPI, Streamlit | Découpage des personnages, décors, animation, lip-sync, montage, API et interface |

Claude (Anthropic) a aidé à écrire et tester le code. Il ne participe pas à la création du film.

## Tests

```
python tests/test_director.py
python tests/test_tale_writer.py
```

Ces tests utilisent de fausses réponses du modèle. Ils vérifient l'agent, le contrôle des contes, et que chaque mot prononcé vient du conte.

## Limites

- Six personnages et huit décors. Un autre personnage est joué par l'un des six.
- Les accessoires de l'histoire ne sont pas dessinés, et il n'y a pas de musique.
- Le lip-sync suit le son, pas les phonèmes exacts.
