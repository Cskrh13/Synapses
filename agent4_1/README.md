# Grand Planificateur — Agent 4.1 (prototype)

## Fonction
Couche additive autour de l'existant : connexion à Ollama, analyse de documents,
propositions pédagogiques structurées, journal de provenance et sauvegarde/reprise.
L'Agent 4.1 **ne remplace pas** `agent3_1_pedagogique.py`, ne modifie pas `competences.json`
et n'applique pas les propositions de changement de schéma.

## Installation (Windows)
Depuis le dossier contenant ces fichiers, avec le Python du projet :

```bat
python -m pip install -r requirements.txt
```

Vérifier qu'Ollama tourne et que le modèle est installé :
```bat
ollama list
```
Si nécessaire : `ollama pull qwen3.5:4b`

## Lancement
Un document :
```bat
python agent4_1.py --input "documents\mon_document.pdf"
```
Dossier, une passe :
```bat
python agent4_1.py --documents documents
```
Surveillance continue (Ctrl+C pour arrêter proprement) :
```bat
python agent4_1.py --documents documents --continuous --interval 30
```

Paramètres : `--model`, `--ollama-url`, `--output`.
Par défaut Ollama est interrogé à `http://localhost:11434` et le modèle `qwen3.5:4b`.

## Sorties
Dans `etat_agent4_1/` :
- `propositions.jsonl` : propositions, provenance, validation de forme, décision humaine nulle.
- `evolutions_schema_a_etudier.jsonl` : suggestions de champs à examiner, non appliquées.
- `rejets.jsonl` : réponses non JSON.
- `erreurs.jsonl` : erreurs de traitement.
- `etat.json` : sources traitées, reprise après arrêt.

Une source identique (empreinte SHA-256 du texte extrait) n'est pas retraitée. Pour forcer une nouvelle analyse, supprimer son entrée `processed_sources` dans `etat.json` ou utiliser un nouveau dossier `--output`.

## Limites de cette version
- La validation est structurelle, pas une validation pédagogique.
- L'extraction PDF dépend de la qualité du texte embarqué; l'OCR n'est pas inclus.
- Le modèle peut omettre, déformer ou inventer : conserver les citations exactes, contrôler les sorties.
- La compatibilité avec le schéma métier historique `competences.json` n'est pas encore un adaptateur de conversion : ce prototype produit un format de propositions séparé, sans écraser l'existant.
- Le mode continu surveille les fichiers du dossier, mais ne détecte pas une modification du fichier déjà traité si le texte extrait reste identique.
