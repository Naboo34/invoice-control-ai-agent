"""Évaluation de bout en bout (étape 5b) : lance l'agent plusieurs fois sur les 11 factures, avec le vrai modèle,
puis fait le bilan. Compter environ 17 minutes par passage.
Lancement : python -u evaluation.py 2>&1 | tee sorties/trace_evaluation.txt"""

import builtins                                 # module standard : ici, pour remplacer input() par des réponses automatiques
import csv                                      # module standard pour lire et écrire les fichiers CSV
import sys                                      # module standard : ici, pour simuler les arguments de la ligne de commande
import time                                     # module standard pour mesurer la durée de chaque passage
from pathlib import Path                        # module standard pour construire des chemins de fichiers

import agent                                    # l'agent évalué : agent.py

NB_PASSAGES = 3                                 # nombre de passages complets sur les 11 factures
DOSSIER_EVALUATION = agent.DOSSIER_SORTIES / "evaluation"   # un journal par passage, et le bilan
CORRIGE = Path(__file__).parent / "data" / "corrige.csv"    # les décisions attendues


def decisions_attendues() -> dict:
    """Lit le corrigé et renvoie {fichier: décision attendue}."""
    with open(CORRIGE, encoding="utf-8", newline="") as f:   # ouvre le corrigé en lecture
        return {ligne["fichier"]: ligne["decision_attendue"] for ligne in csv.DictReader(f)}


def reponse_automatique(invite: str = "") -> str:
    """Remplace input() : répond « demander des pièces » à chaque validation humaine, avec un commentaire fixe."""
    return "p" if "Décision" in invite else "évaluation automatique"


def un_passage(numero: int) -> tuple:
    """Lance l'agent sur toutes les factures ; renvoie (lignes du journal, durée en minutes)."""
    agent.JOURNAL_DECISIONS = DOSSIER_EVALUATION / f"passage_{numero}.csv"  # un journal propre à ce passage
    sys.argv = ["agent.py"]                     # aucun argument : toutes les factures du dossier
    debut = time.time()                         # l'heure de départ, en secondes
    agent.main()                                # le traitement complet, exactement comme en vrai
    duree = (time.time() - debut) / 60          # la durée, en minutes
    with open(agent.JOURNAL_DECISIONS, encoding="utf-8-sig", newline="") as f:  # relit le journal du passage
        return list(csv.DictReader(f, delimiter=";")), duree


def analyser(lignes: list, attendues: dict) -> dict:
    """Compare un passage au corrigé et compte les incidents."""
    plus_prudentes, dangereuses = [], []        # les décisions différentes du corrigé, selon leur sens
    for ligne in lignes:
        obtenue, attendue = ligne["decision_finale"], attendues[ligne["fichier"]]
        if agent.GRAVITE[obtenue] > agent.GRAVITE[attendue]:     # plus prudente que prévu : un coût, pas un risque
            plus_prudentes.append(f"{ligne['fichier']} ({obtenue})")
        elif agent.GRAVITE[obtenue] < agent.GRAVITE[attendue]:   # MOINS prudente que prévu : une erreur grave
            dangereuses.append(f"{ligne['fichier']} ({obtenue} au lieu de {attendue})")
    return {
        "conformes": len(lignes) - len(plus_prudentes) - len(dangereuses),  # décisions identiques au corrigé
        "plus_prudentes": " | ".join(plus_prudentes),
        "dangereuses": " | ".join(dangereuses),
        "v3": sum(ligne["version_finale"] == "V3" for ligne in lignes),     # écarts trouvés par le vérificateur
        "verifications_impossibles": sum("Vérification indépendante impossible" in ligne["alerte"] for ligne in lignes),
        "modele_indisponible": sum("indisponible" in ligne["alerte"] or "Relecture impossible" in ligne["alerte"]
                                   for ligne in lignes),                      # pannes du rédacteur ou du relecteur
    }


def main() -> None:
    DOSSIER_EVALUATION.mkdir(parents=True, exist_ok=True)   # crée sorties/evaluation/ si besoin
    builtins.input = reponse_automatique        # plus aucune question posée dans le terminal
    attendues = decisions_attendues()           # le corrigé
    bilan = []                                  # une ligne par passage

    for numero in range(1, NB_PASSAGES + 1):    # passage n° 1, 2, 3
        print(f"\n========== Passage {numero} sur {NB_PASSAGES} ==========")
        lignes, duree = un_passage(numero)
        bilan.append({"passage": numero, "factures": len(lignes), **analyser(lignes, attendues),
                      "duree_minutes": round(duree, 1)})

    with open(DOSSIER_EVALUATION / "bilan.csv", "w", newline="", encoding="utf-8-sig") as f:  # le bilan, pour Excel
        writer = csv.DictWriter(f, fieldnames=list(bilan[0].keys()), delimiter=";")
        writer.writeheader()
        writer.writerows(bilan)

    print("\n========== BILAN ==========")
    for b in bilan:                             # une ligne de résumé par passage
        print(f"Passage {b['passage']} : {b['conformes']}/{b['factures']} conformes | "
              f"plus prudentes : {b['plus_prudentes'] or 'aucune'} | DANGEREUSES : {b['dangereuses'] or 'aucune'} | "
              f"V3 : {b['v3']} | vérifications impossibles : {b['verifications_impossibles']} | "
              f"modèle indisponible : {b['modele_indisponible']} | {b['duree_minutes']} min")
    total = sum(b["conformes"] for b in bilan)
    print(f"\nTotal : {total}/{sum(b['factures'] for b in bilan)} décisions conformes au corrigé.")
    print(f"Bilan enregistré : {DOSSIER_EVALUATION / 'bilan.csv'}")


if __name__ == "__main__":                      # vrai seulement si on lance ce fichier directement
    main()