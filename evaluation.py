"""Évaluation de bout en bout (étape 5b) : lance l'agent plusieurs fois sur les 11 factures, avec le vrai modèle,
puis fait le bilan. Compter environ 17 minutes par passage.
Lancement : python -u evaluation.py 2>&1 | tee sorties/trace_evaluation.txt

Étape 5c : on peut choisir le modèle rédacteur et le nombre de passages (le vérificateur ne change pas) :
    python -u evaluation.py anthropic/claude-sonnet-5-5 3 2>&1 | tee sorties/trace_sonnet.txt
Et recalculer le bilan de journaux déjà produits, sans relancer l'agent :
    python evaluation.py --relire sorties/evaluation"""

import builtins                                 # module standard : ici, pour remplacer input() par des réponses automatiques
import csv                                      # module standard pour lire et écrire les fichiers CSV
import sys                                      # module standard : ici, pour simuler les arguments de la ligne de commande
import time                                     # module standard pour mesurer la durée de chaque passage
from pathlib import Path                        # module standard pour construire des chemins de fichiers

import litellm                                  # le connecteur multi-fournisseurs : ici, pour un réglage global
import agent                                    # l'agent évalué : agent.py

NB_PASSAGES = 3                                 # nombre de passages complets sur les 11 factures (valeur par défaut)
DOSSIER_EVALUATION = agent.DOSSIER_SORTIES / "evaluation"   # un journal par passage, et le bilan
CORRIGE = Path(__file__).parent / "data" / "corrige.csv"    # les décisions attendues


def decisions_attendues() -> dict:
    """Lit le corrigé et renvoie {fichier: décision attendue}."""
    with open(CORRIGE, encoding="utf-8", newline="") as f:   # ouvre le corrigé en lecture
        return {ligne["fichier"]: ligne["decision_attendue"] for ligne in csv.DictReader(f)}


def reponse_automatique(invite: str = "") -> str:
    """Remplace input() : répond « demander des pièces » à chaque validation humaine, avec un commentaire fixe."""
    return "p" if "Décision" in invite else "évaluation automatique"


def lire_journal(chemin: Path) -> list:
    """Relit un journal de décisions (format Excel : utf-8-sig et « ; ») et renvoie ses lignes."""
    with open(chemin, encoding="utf-8-sig", newline="") as f:  # relit le journal du passage
        return list(csv.DictReader(f, delimiter=";"))


def un_passage(dossier: Path, numero: int) -> tuple:
    """Lance l'agent sur toutes les factures ; renvoie (lignes du journal, durée en minutes)."""
    agent.JOURNAL_DECISIONS = dossier / f"passage_{numero}.csv"  # un journal propre à ce passage
    sys.argv = ["agent.py"]                     # aucun argument : toutes les factures du dossier
    debut = time.time()                         # l'heure de départ, en secondes
    agent.main()                                # le traitement complet, exactement comme en vrai
    duree = (time.time() - debut) / 60          # la durée, en minutes
    return lire_journal(agent.JOURNAL_DECISIONS), duree


def v2_imparfaite(alerte: str) -> bool:
    """Vrai si l'alerte signale des problèmes restants dans la V2 (on ignore ceux de la V1 et de la V3)."""
    if "V2 : " not in alerte:                   # aucune alerte sur la V2
        return False
    partie_v2 = alerte.split("V2 : ", 1)[1].split("V3 : ")[0]  # le texte entre « V2 : » et « V3 : » (ou la fin)
    return "Problèmes restants" in partie_v2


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
        "desaccords": sum(ligne["decision_modele"] not in ("", ligne["decision_systeme"])
                          for ligne in lignes),       # le rédacteur a proposé une autre décision que le code (V1)
        "v1_a_reprendre": sum(bool(ligne["retours_v1"]) for ligne in lignes),   # V1 refusées par les contrôles du code
        "v2_imparfaites": sum(v2_imparfaite(ligne["alerte"]) for ligne in lignes),  # problèmes restants après relecture
        "v3": sum(ligne["version_finale"] == "V3" for ligne in lignes),     # écarts trouvés par le vérificateur
        "verifications_impossibles": sum("Vérification indépendante impossible" in ligne["alerte"] for ligne in lignes),
        "modele_indisponible": sum("indisponible" in ligne["alerte"] or "Relecture impossible" in ligne["alerte"]
                                   for ligne in lignes),                      # pannes du rédacteur ou du relecteur
    }


def afficher_et_enregistrer(bilan: list, fichier: Path) -> None:
    """Affiche le bilan dans le terminal et l'enregistre en CSV pour Excel."""
    with open(fichier, "w", newline="", encoding="utf-8-sig") as f:  # le bilan, pour Excel
        writer = csv.DictWriter(f, fieldnames=list(bilan[0].keys()), delimiter=";")
        writer.writeheader()
        writer.writerows(bilan)

    print("\n========== BILAN ==========")
    for b in bilan:                             # une ligne de résumé par passage
        print(f"Passage {b['passage']} : {b['conformes']}/{b['factures']} conformes | "
              f"plus prudentes : {b['plus_prudentes'] or 'aucune'} | DANGEREUSES : {b['dangereuses'] or 'aucune'} | "
              f"désaccords : {b['desaccords']} | V1 à reprendre : {b['v1_a_reprendre']} | "
              f"V2 imparfaites : {b['v2_imparfaites']} | V3 : {b['v3']} | "
              f"vérifications impossibles : {b['verifications_impossibles']} | "
              f"modèle indisponible : {b['modele_indisponible']} | {b['duree_minutes'] or '?'} min")  # « ? » : durée inconnue
    total = sum(b["conformes"] for b in bilan)
    print(f"\nTotal : {total}/{sum(b['factures'] for b in bilan)} décisions conformes au corrigé.")
    print(f"Bilan enregistré : {fichier}")


def relire(dossier: Path) -> None:
    """Recalcule le bilan à partir des journaux passage_*.csv d'un dossier, sans relancer l'agent."""
    attendues = decisions_attendues()           # le corrigé
    bilan = []                                  # une ligne par journal trouvé
    for chemin in sorted(dossier.glob("passage_*.csv")):     # passage_1.csv, passage_2.csv...
        lignes = lire_journal(chemin)
        bilan.append({"modele": "(journaux existants)", "passage": chemin.stem.split("_")[1],
                      "factures": len(lignes), **analyser(lignes, attendues),
                      "duree_minutes": ""})     # durée inconnue : elle n'est pas dans le journal
    if not bilan:                               # aucun journal dans ce dossier
        print(f"Aucun fichier passage_*.csv dans {dossier}")
        return
    afficher_et_enregistrer(bilan, dossier / "bilan_relu.csv")  # nom différent : l'ancien bilan.csv est conservé


def main() -> None:
    arguments = sys.argv[1:]                    # ce qui est tapé après « python evaluation.py »
    if arguments and arguments[0] == "--relire":             # mode « recalcul » : on ne relance pas l'agent
        relire(Path(arguments[1]) if len(arguments) > 1 else DOSSIER_EVALUATION)
        return

    if arguments:                               # 1er argument : le modèle rédacteur à évaluer
        agent.MODELE = arguments[0]             # remplace le modèle de agent.py le temps de l'évaluation (agent.py n'est pas modifié)
    litellm.drop_params = True                  # retire les réglages qu'un modèle refuse, au lieu de bloquer l'appel
                                                # (ex. : Claude Sonnet 5.5 n'accepte que temperature=1 ; Qwen et gpt-oss gardent 0.2)
    nb_passages = int(arguments[1]) if len(arguments) > 1 else NB_PASSAGES  # 2e argument : le nombre de passages
    dossier = DOSSIER_EVALUATION / agent.MODELE.split("/")[-1]  # un sous-dossier par modèle (ex. : claude-sonnet-5-5)

    dossier.mkdir(parents=True, exist_ok=True)  # crée le sous-dossier si besoin
    builtins.input = reponse_automatique        # plus aucune question posée dans le terminal
    attendues = decisions_attendues()           # le corrigé
    bilan = []                                  # une ligne par passage
    print(f"Modèle rédacteur évalué : {agent.MODELE}  |  vérificateur : {agent.MODELE_VERIFICATEUR}")

    for numero in range(1, nb_passages + 1):    # passage n° 1, 2, 3
        print(f"\n========== Passage {numero} sur {nb_passages} ==========")
        lignes, duree = un_passage(dossier, numero)
        bilan.append({"modele": agent.MODELE, "passage": numero, "factures": len(lignes),
                      **analyser(lignes, attendues), "duree_minutes": round(duree, 1)})

    afficher_et_enregistrer(bilan, dossier / "bilan.csv")


if __name__ == "__main__":                      # vrai seulement si on lance ce fichier directement
    main()