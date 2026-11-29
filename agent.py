"""Agent contrôleur (fiche V1 -> réflexion -> V2) et sous-agent vérificateur (étape 4).
Étape 4.1 : l'orchestration en code (contrôles imposés, règles de décision, validation humaine, journal)."""

import csv                                      # module standard pour écrire le journal des décisions
from datetime import datetime                   # module standard pour horodater chaque décision
from pathlib import Path                        # module standard pour construire des chemins de fichiers

from outils import (DOSSIER_FACTURES, lire_facture_pdf, verifier_iban,   # nos outils, importés depuis outils.py
                    detecter_doublons, verifier_montants, verifier_registre)

SEUIL_VALIDATION = 10000.0                      # règle de délégation : au-delà de ce TTC, validation humaine obligatoire
DOSSIER_SORTIES = Path(__file__).parent / "sorties"                 # dossier des fichiers produits par l'agent
JOURNAL_DECISIONS = DOSSIER_SORTIES / "journal_decisions.csv"       # la piste d'audit : une ligne par facture
CHOIX_HUMAINS = {"a": "AUTORISÉ", "r": "REJETÉ", "p": "PIÈCES DEMANDÉES"}  # les réponses possibles du valideur


def controles_imposes(nom_fichier: str) -> dict:
    """Exécute les 4 contrôles critiques en code : ils ne dépendent jamais d'un choix du modèle."""
    return {                                    # un résultat par contrôle, avec les valeurs exactes du PDF
        "iban": verifier_iban(nom_fichier),
        "doublons": detecter_doublons(nom_fichier),
        "montants": verifier_montants(nom_fichier),
        "registre": verifier_registre(nom_fichier),
    }


def decision_minimale(facture: dict, controles: dict) -> tuple:
    """Applique les règles de décision et renvoie (décision, motifs).
    Gravité décroissante : VALIDATION HUMAINE, puis RECTIFIER, puis PAYER."""
    motifs = []                                 # toutes les raisons de la décision
    validation_humaine = False                  # devient True dès qu'une règle l'exige
    rectification = False                       # devient True si un montant est faux

    for nom_controle, resultat in controles.items():        # passe en revue les 4 contrôles
        if "erreur" in resultat:                # un contrôle n'a pas pu s'exécuter
            motifs.append(f"Contrôle « {nom_controle} » impossible : {resultat['erreur']}")
            validation_humaine = True           # un contrôle manquant = un humain doit regarder
            continue                            # passe au contrôle suivant
        motifs.extend(resultat["anomalies"])    # ajoute les anomalies de ce contrôle aux motifs
        if resultat["validation_humaine"]:      # ce contrôle exige un humain
            validation_humaine = True
        if resultat.get("rectification_requise"):  # .get : seul verifier_montants a cette clé
            rectification = True

    if facture["champs_manquants"]:             # des champs illisibles sur la facture
        motifs.append(f"Champs illisibles sur la facture : {', '.join(facture['champs_manquants'])}.")
        validation_humaine = True

    ttc = facture["total_ttc"]                  # le montant TTC lu dans le PDF
    if ttc is not None and ttc > SEUIL_VALIDATION:          # règle de délégation de l'entreprise
        motifs.append(f"Montant de {ttc:.2f} € TTC au-dessus du seuil de délégation ({SEUIL_VALIDATION:.0f} €).")
        validation_humaine = True

    if validation_humaine:                      # la règle la plus grave l'emporte
        return "VALIDATION HUMAINE", motifs
    if rectification:
        return "RECTIFIER", motifs
    return "PAYER", motifs                      # aucune anomalie


def demander_validation() -> dict:
    """Arrête le traitement et demande une décision à un humain, avec un commentaire obligatoire."""
    reponse = ""                                # la réponse du valideur, vide au départ
    while reponse not in CHOIX_HUMAINS:         # on redemande tant que la réponse n'est pas a, r ou p
        reponse = input("  Décision : (a) autoriser le paiement, (r) rejeter, (p) demander des pièces : ").strip().lower()
    commentaire = ""                            # le commentaire, vide au départ
    while not commentaire:                      # on redemande tant que le commentaire est vide
        commentaire = input("  Commentaire (obligatoire, pour la piste d'audit) : ").strip()
    return {"decision_humaine": CHOIX_HUMAINS[reponse], "commentaire": commentaire}


def ecrire_journal(lignes: list) -> None:
    """Écrit le journal des décisions dans sorties/journal_decisions.csv."""
    DOSSIER_SORTIES.mkdir(exist_ok=True)        # crée le dossier sorties/ s'il n'existe pas
    with open(JOURNAL_DECISIONS, "w", newline="", encoding="utf-8") as f:  # newline="" évite des lignes vides sous Windows
        writer = csv.DictWriter(f, fieldnames=list(lignes[0].keys()))      # écrit des dictionnaires
        writer.writeheader()                    # la ligne d'en-têtes
        writer.writerows(lignes)                # une ligne par facture


def main() -> None:
    journal = []                                # les lignes du journal, remplies facture par facture
    for nom_fichier in sorted(p.name for p in DOSSIER_FACTURES.glob("*.pdf")):  # TOUS les PDF du dossier
        facture = lire_facture_pdf(nom_fichier) # lit la facture
        if "erreur" in facture:                 # PDF illisible : impossible de contrôler
            decision, motifs = "VALIDATION HUMAINE", [facture["erreur"]]
        else:                                   # sinon, contrôles imposés puis règles de décision
            decision, motifs = decision_minimale(facture, controles_imposes(nom_fichier))

        print(f"\n{nom_fichier} : {decision}")  # affiche la décision du système
        for motif in motifs:                    # puis chacun de ses motifs
            print(f"  - {motif}")

        humain = {"decision_humaine": "", "commentaire": ""}  # vide si aucun humain n'intervient
        if decision == "VALIDATION HUMAINE":    # cas à risque : arrêt et décision humaine
            humain = demander_validation()

        journal.append({                        # une ligne de la piste d'audit
            "horodatage": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),  # date et heure de la décision
            "fichier": nom_fichier,
            "numero": facture.get("numero"),    # .get : renvoie None si la facture était illisible
            "fournisseur": facture.get("fournisseur"),
            "decision_systeme": decision,
            "motifs": " | ".join(motifs),       # tous les motifs sur une seule ligne
            **humain,                           # ajoute decision_humaine et commentaire
        })

    ecrire_journal(journal)                     # enregistre la piste d'audit
    print(f"\nJournal enregistré : {JOURNAL_DECISIONS}")


if __name__ == "__main__":                      # vrai seulement si on lance ce fichier directement
    main()