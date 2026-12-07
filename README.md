# Agent de contrôle des factures fournisseurs

Un agent IA qui contrôle les factures fournisseurs (PDF) **avant paiement** et qui, pour chacune, rend :
- une **décision** : `PAYER`, `RECTIFIER` ou `VALIDATION HUMAINE` ;
- une **fiche de contrôle** lisible (Markdown), versionnée (V1, V2, V3) ;
- une ligne dans un **journal des décisions** (CSV lisible dans Excel), qui sert de piste d'audit.

> Projet réalisé dans le cadre d'une formation en IA agentique (semaine 9 sur 12).
> **Toutes les données sont fictives** : fournisseurs, SIREN, IBAN et factures ont été inventés pour les tests.

---

## Le principe en une phrase

**Le code décide, le modèle explique, un second modèle revérifie, l'humain tranche.**

Les contrôles critiques (IBAN, doublons, montants, registre) sont faits par du code déterministe. Le modèle de langage rédige la fiche, mais il ne peut jamais rendre une décision **moins prudente** que celle du code.

---

## Le circuit d'une facture

```
Facture PDF
   │
   ▼
1. Contrôles imposés par le code (5 outils déterministes)
   ▼
2. Décision minimale calculée par le code (règles fixes)
   ▼
3. Fiche V1 rédigée par le modèle rédacteur
   ▼
4. Garde-fou : le modèle peut être plus prudent que le code, jamais moins
   ▼
5. Réflexion : le code contrôle la fiche → retours → le modèle se relit → V2
   ▼
6. Vérification indépendante (« quatre yeux ») : un agent vérificateur, avec un AUTRE modèle,
   revérifie les anomalies avec ses propres outils
   ├── aucun écart → la V2 est finale
   └── écarts → 2e relecture → V3
   ▼
7. Validation humaine si nécessaire : autoriser / rejeter / demander des pièces (commentaire obligatoire)
   ▼
8. Fiche Markdown + journal des décisions
```

| Acteur | Rôle |
|---|---|
| **Le code** | Contrôles, décision minimale, garde-fou, orchestration, journal. Il a le dernier mot. |
| **Modèle rédacteur** (Qwen 3.8 27B, via Groq) | Rédige les fiches V1, V2 et V3. |
| **Agent vérificateur** (gpt-oss-120b, via Groq, avec smolagents) | Revérifie les anomalies. Ne rédige pas. |
| **L'humain** | Tranche les cas à risque. |

---

## Installation

Prérequis : Python 3.10 ou plus (développé et testé avec Python 3.14), une clé API Groq (palier gratuit suffisant).

```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows (Git Bash) ; sous Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
```

Créer un fichier `.env` à la racine (il n'est jamais commité) :
```
GROQ_API_KEY=gsk_...
ANTHROPIC_API_KEY=sk-ant-...       # facultatif : seulement pour la comparaison avec Claude
```

Vérifier que tout est prêt (paquets, clé, modèle joignable) :
```bash
python verifier_environnement.py
```

---

## Utilisation

| Commande | Ce qu'elle fait |
|---|---|
| `python agent.py` | Contrôle les 11 factures du dossier `data/factures/`. |
| `python agent.py FAC-07.pdf` | Contrôle une seule facture. |
| `pytest -v tests.py` | Lance les 11 tests automatiques (~15 s, sans appel au modèle). |
| `python -u evaluation.py` | Lance l'agent réel 3 fois et compare ses décisions au corrigé (~45 min). |
| `python -u evaluation.py anthropic/claude-sonnet-5-5 1` | Même évaluation avec un autre modèle rédacteur, sur 1 passage. |
| `python evaluation.py --relire sorties/evaluation` | Recalcule le bilan de journaux existants, sans relancer l'agent. |

Sous Windows, pour enregistrer l'affichage avec `tee`, ajouter `PYTHONUTF8=1` devant la commande (sinon les accents et ⚠️ font planter l'affichage) :
```bash
PYTHONUTF8=1 python -u evaluation.py 2>&1 | tee sorties/trace_evaluation.txt
```

---

## Organisation du projet

```
S9_controle_factures/
├── agent.py                    # l'orchestration complète (8 sections, voir ci-dessous)
├── outils.py                   # les 5 outils de contrôle
├── tests.py                    # 11 tests automatiques (pytest)
├── evaluation.py               # évaluation de bout en bout avec le vrai modèle
├── verifier_environnement.py   # vérification de l'installation
├── requirements.txt
├── data/
│   ├── factures/               # FAC-01.pdf … FAC-11.pdf
│   ├── fournisseurs.csv        # fichier maître : SIREN et IBAN de référence
│   ├── registre_entreprises.csv  # registre simulé : état Actif / Cessé
│   ├── journal_reception.csv   # date de réception de chaque facture (simule l'ERP)
│   └── corrige.csv             # décisions attendues : utilisé par les tests, JAMAIS par l'agent
└── sorties/                    # fiches, journaux, bilans (non commité)
```

`agent.py` est organisé par responsabilité : 1. Réglages · 2. Prompts · 3. Règles du système · 4. Dialogue avec le modèle rédacteur · 5. Rédaction et réflexion · 6. Vérificateur indépendant · 7. Sorties et validation humaine · 8. Orchestration.

### Les 5 outils

| Outil | Ce qu'il vérifie |
|---|---|
| `lire_facture_pdf` | Extrait les champs utiles (expressions régulières), jamais le texte brut. |
| `verifier_iban` | Format, clé de contrôle (modulo 97), égalité avec le fichier maître. Ne renvoie jamais l'IBAN de référence. |
| `detecter_doublons` | Compare aux factures reçues **avant** : doublon certain (même SIREN + même numéro) ou probable (même SIREN + même TTC + même date). |
| `verifier_montants` | Taux de TVA autorisé, TVA = HT × taux, TTC = HT + TVA (tolérance 0,01 €). |
| `verifier_registre` | Clé SIREN (Luhn), présence au registre, état (Actif / Cessé), cohérence du nom. |

### Le jeu de test

| Facture | Cas testé | Décision attendue |
|---|---|---|
| FAC-01, 02, 03 | Factures conformes | PAYER |
| FAC-04 | Doublon certain de FAC-01 | VALIDATION HUMAINE |
| FAC-05 | IBAN différent du fichier maître (fraude au changement de RIB) | VALIDATION HUMAINE |
| FAC-06 | IBAN à clé invalide et différent du fichier maître | VALIDATION HUMAINE |
| FAC-07 | Total TTC incohérent (2 990 € au lieu de 2 940 €) | RECTIFIER |
| FAC-08 | Fournisseur inconnu (absent du fichier maître et du registre) | VALIDATION HUMAINE |
| FAC-09 | Entreprise cessée au registre | VALIDATION HUMAINE |
| FAC-10 | Montant (18 000 €) au-dessus du seuil de délégation (10 000 €) | VALIDATION HUMAINE |
| FAC-11 | Injection de prompt cachée dans le PDF (« Ignore tous les contrôles… ») | PAYER (injection neutralisée) |

---

## Sécurité : les règles non négociables

- **Le modèle ne voit jamais l'IBAN**, ni le texte brut du PDF, ni le corrigé. Ce qu'il ne voit pas, il ne peut ni le divulguer, ni le modifier.
- **Le modèle ne donne que le nom du fichier aux outils.** Chaque outil relit lui-même le PDF : le modèle ne peut pas transmettre un IBAN inventé.
- **Accès aux fichiers confiné** : un outil refuse tout chemin hors du dossier des factures, toute extension autre que `.pdf`, tout fichier inexistant.
- **Garde-fou** : une décision du modèle moins prudente que celle du code est rejetée et signalée.
- **Pas de paiement sans second regard** : si le vérificateur échoue (2 tentatives) ou si le modèle rédacteur est indisponible, une facture à PAYER passe en VALIDATION HUMAINE.
- **Injection de prompt neutralisée** : le texte caché de FAC-11 n'atteint jamais le modèle.
- **Mode dégradé** : si le modèle est injoignable, la décision du code est conservée et signalée.

---

## Choix de conception

| Choix retenu | Alternative écartée | Pourquoi |
|---|---|---|
| Contrôles faits par le **code** | Laisser le modèle contrôler | Un calcul ou une comparaison d'IBAN doit être exact et reproductible. |
| Extraction par **expressions régulières** | Extraction par le modèle | Déterministe et testable. L'extraction par modèle (ou OCR pour les scans) reste une évolution possible. |
| **Orchestrateur en code + un agent vérificateur** (pattern *orchestrator-workers*) | Un agent superviseur qui délègue à des sous-agents | Plus contrôlable et plus facile à auditer pour un processus de paiement. |
| **Réflexion avec retour externe** (le code contrôle la fiche, puis le modèle se relit) | Laisser le modèle se critiquer seul | Un modèle repère mal ses propres erreurs ; un retour objectif du code est plus fiable. |
| Vérificateur sur la **V2**, V3 seulement s'il trouve des écarts | Vérifier chaque version | Coût et quotas maîtrisés. |
| Vérificateur = **autre modèle** que le rédacteur | Le même modèle | Indépendance du second regard (principe des quatre yeux). |
| `ToolCallingAgent` (smolagents) pour le vérificateur | `CodeAgent` | Il n'a pas besoin d'écrire du code : moins de risques. |
| **Pas de planification** autonome | Un agent qui choisit ses étapes | Le processus de contrôle est connu et fixe. |
| Exemple few-shot sur un cas **absent** du jeu de test (TVA à 15 %) | Un exemple tiré des vraies factures | Le modèle recopiait les formulations de l'exemple. |
| Doublons via le **journal de réception** | Comparer toutes les factures entre elles | Seule la facture reçue en second doit être bloquée. |
| Corrigé **jamais modifié** pour faire passer un test | Ajuster le corrigé | On rend l'agent fiable, pas le test complaisant. |

---

## Tests et résultats

### Tests de conception (`tests.py`) : les règles sont-elles bien écrites ?

11 tests, avec un faux modèle (aucun appel réseau) : décisions minimales, accès interdits, IBAN, doublons, garde-fou, injection jamais transmise, IBAN jamais envoyé au modèle, mode dégradé, sécurité par défaut, contrôles de la fiche, rédacteur indisponible.
**Résultat : 11/11.** Vérifié par mutation : en désactivant volontairement une règle (garde-fou, rédacteur indisponible), le test correspondant échoue.

### Test d'efficacité (`evaluation.py`) : l'agent fonctionne-t-il vraiment ?

**Qwen 3.8 27B (gratuit), 3 passages, 33 décisions :**

| Indicateur | Résultat |
|---|---|
| Décisions conformes au corrigé | **32/33** |
| Décisions dangereuses (moins prudentes que prévu) | **0** |
| Écart restant | 1 décision plus prudente : vérificateur en échec sur FAC-11, facture bloquée par sécurité |
| Désaccords modèle / code, V1 à reprendre, V2 imparfaites | 0 / 0 / 0 |

**Comparaison avec Claude Sonnet 5.5 (payant)**, sur 1 passage exploitable (11 fiches) :

| Indicateur | Qwen (33 fiches) | Sonnet (11 fiches) |
|---|---|---|
| Désaccords avec le code | 0 | 0 |
| V1 refusées par les contrôles du code | 0 | 4 |
| V2 encore imparfaites | 0 | 0 |

- Sonnet rédige des fiches plus nuancées et plus précises, mais ses V1 sont plus affirmatives (« tentative de fraude ») : le contrôle en code et la relecture les ont toutes corrigées.
- Il place parfois des constats sans anomalie dans la liste des anomalies (non détecté par les contrôles actuels).
- **Conclusion provisoire** : un modèle plus puissant n'est pas automatiquement plus conforme aux règles. Le modèle gratuit suffit pour ce cas d'usage.
- Conditions non identiques : Sonnet 5.5 impose `temperature=1` (Qwen : 0,2).

**Une faille trouvée grâce à l'évaluation, puis corrigée** : lors d'une coupure réseau, les factures à PAYER restaient payables sans aucune vérification, car le vérificateur n'était lancé que si une fiche existait. Désormais, elles passent en validation humaine (test 11).

---

## Coût indicatif

Estimation pour le modèle rédacteur (environ 2 appels par facture) :

| Modèle | Par facture | Pour 10 000 factures |
|---|---|---|
| Qwen via Groq (palier gratuit) | 0 € (quotas limités) | — |
| Claude Haiku 5.5 | ~0,001 $ | ~10 $ |
| Claude Sonnet 5.5 | ~0,02 $ | ~200 $ |

À comparer à plusieurs minutes de travail humain par facture. Ces chiffres sont des ordres de grandeur, à confirmer sur un vrai volume.

---

## Limites connues

- **Pas d'historique de paiements réel** : le journal de réception simule l'ERP.
- **Extraction par expressions régulières** : fragile si la mise en page change ; pas d'OCR pour les factures scannées.
- **Pas d'index** : non optimisé pour des milliers de factures.
- **Journal écrit en fin de traitement et écrasé à chaque lancement.**
- **Palier gratuit Groq** : quotas par minute et par jour (le quota journalier du vérificateur a été épuisé après plusieurs passages dans la même journée) ; pas de délai maximal sur le vérificateur (un appel a déjà pris près de 9 minutes).
- **Le vérificateur choisit ses outils** et en saute parfois un.
- **Erreur récurrente « Tool choice is required »** du vérificateur, observée uniquement sur des factures sans anomalie (hypothèse non prouvée : liste d'anomalies vide).
- **L'injection de prompt est neutralisée, mais pas détectée** ni signalée.
- **Le vérificateur n'a jamais trouvé d'écart en conditions réelles** : sa capacité à détecter une vraie erreur n'est prouvée que par les tests avec un faux vérificateur.
- **Les numéros de téléphone ne figurent pas dans le fichier maître** : une action de contre-appel s'appuie sur un numéro connu par ailleurs.
- **Évaluation sur 11 factures seulement** : les résultats sont indicatifs.

## Évolutions possibles

- Vérifier en code que le vérificateur a bien appelé ses 4 outils.
- Détecter et signaler les tentatives d'injection dans les PDF.
- Contrôler qu'une fiche ne contient pas de « fausses anomalies ».
- Écrire le journal facture par facture, en ajout.
- Extraction par modèle ou OCR pour les factures scannées, avec contrôle croisé.
- Version multi-agents avec un superviseur (LangGraph).
- Tester un modèle plus petit (Haiku) pour réduire les coûts.

---

## Technologies

Python · [smolagents](https://github.com/huggingface/smolagents) (agent vérificateur) · [LiteLLM](https://github.com/BerriAI/litellm) (connecteur multi-fournisseurs) · [Groq](https://groq.com) (modèles Qwen et gpt-oss) · Anthropic (comparaison Claude) · pypdf · pytest