# Colab : le film avec Atlas-Chat

1. Dans Drive, dossier `MyDrive/hikaya-ai` : mettre `Hikaya_Colab_Final.ipynb`. Le code vient de GitHub. Pour les voix Gemini : ajouter la clé dans Secrets (🔑), nom `GEMINI_API_KEY`.
2. Double-clic sur le notebook, puis Exécution → Modifier le type d'exécution → **T4 GPU**.
3. Cliquer ▶ sur chaque cellule, dans l'ordre. À la cellule 2, accepter l'accès à Drive.
4. À la fin, `Hikaya_film.mp4` et `director_report.json` sont dans `MyDrive/hikaya-ai`.
5. Sur le PC : interface → « Importer un film de Colab » → choisir ces deux fichiers.
6. **Pas de GPU** (`nvidia-smi` échoue) : refaire l'étape 2. Quota épuisé : attendre, ou utiliser le mode règles sur le PC.
7. **Erreur rouge de pip sur `bigframes` / `pillow`** : sans effet sur le projet, continuer.
8. **Connection refused 11434** : relancer la cellule 4, puis la 5.
9. **Voice generation failed** : relancer la cellule 8, les voix déjà faites sont gardées.
10. **Session déconnectée** : relancer depuis la cellule 2, le modèle reste sur Drive.

## L'interface dans Colab
1. Une seule session GPU à la fois : fermer les autres (Exécution → Gérer les sessions).
2. Ouvrir `notebooks/Hikaya_Interface_Colab.ipynb` dans Colab. Icône 🔑 : ajouter `GEMINI_API_KEY` et activer l'accès au notebook.
3. ▶ sur la cellule 1 (code, Ollama, Atlas-Chat-9B sur le GPU), attendre « واجد », puis ▶ sur la cellule 2 : l'interface s'affiche.
4. Chaque film est copié dans `MyDrive/hikaya-ai/films`.
