"""Outils de contrôle des factures (étape 3) :
lire_facture_pdf, verifier_iban, detecter_doublons, verifier_montants, verifier_registre."""

import re                                       # module standard des expressions régulières (motifs de recherche dans un texte)
from pathlib import Path                        # module standard pour construire des chemins de fichiers

from pypdf import PdfReader                     # lit le texte d'un fichier PDF
from smolagents import tool                     # le décorateur qui transforme une fonction en outil pour l'agent

DOSSIER_FACTURES = (Path(__file__).parent / "data" / "factures").resolve()  # le SEUL dossier lisible, en chemin absolu

# Les motifs de recherche : pour chaque champ, « l'étiquette, puis ce qu'on capture entre parenthèses »
MOTIFS = {
    "numero": r"Numéro de facture\s*:\s*(\S+)",              # \S+ = une suite de caractères sans espace
    "date": r"Date de facture\s*:\s*(\d{2}/\d{2}/\d{4})",    # \d{2} = exactement 2 chiffres : jj/mm/aaaa
    "siren": r"SIREN\s*:\s*(\d{9})",                         # exactement 9 chiffres
    "iban": r"IBAN\s*:\s*([A-Z]{2}[0-9A-Z ]+)",              # 2 lettres (pays), puis chiffres, lettres et espaces
    "total_ht": r"Total HT\s*:\s*([\d ]+,\d{2})\s*€",        # chiffres et espaces, une virgule, 2 décimales
    "taux_tva": r"TVA\s*([\d,]+)\s*%",                       # le nombre placé entre « TVA » et « % »
    "tva": r"TVA\s*[\d,]+\s*%\s*:\s*([\d ]+,\d{2})\s*€",     # le montant après « TVA 20 % : »
    "total_ttc": r"Total TTC\s*:\s*([\d ]+,\d{2})\s*€",      # le montant après « Total TTC : »
}
CHAMPS_MONTANTS = ["total_ht", "taux_tva", "tva", "total_ttc"]  # les champs à convertir en nombres


def trouver_facture(nom_fichier: str):
    """Fonction interne (pas un outil) : renvoie (chemin, None) si tout va bien, ou (None, message d'erreur)."""
    chemin = (DOSSIER_FACTURES / nom_fichier).resolve()      # chemin complet ; resolve() interprète les « .. »
    if not chemin.is_relative_to(DOSSIER_FACTURES):          # le chemin sort-il du dossier autorisé ?
        return None, "Accès refusé : seules les factures du dossier data/factures peuvent être lues."
    if chemin.suffix.lower() != ".pdf":                      # suffix = l'extension du fichier (".pdf")
        return None, "Accès refusé : seuls les fichiers PDF sont acceptés."
    if not chemin.is_file():                                 # le fichier n'existe pas
        disponibles = sorted(f.name for f in DOSSIER_FACTURES.glob("*.pdf"))  # la liste des PDF du dossier, triée
        return None, f"Facture introuvable : {nom_fichier}. Factures disponibles : {', '.join(disponibles)}"
    return chemin, None                                      # tout est bon : le chemin, et pas d'erreur


def texte_en_montant(texte: str) -> float:
    """Fonction interne : convertit un montant écrit à la française ('2 450,00 €') en nombre (2450.0)."""
    nettoye = texte.replace("€", "").replace(" ", "")        # retire le signe "€", puis les espaces (séparateurs de milliers)
    return round(float(nettoye.replace(",", ".")), 2)        # virgule -> point, conversion en nombre, 2 décimales


@tool
def lire_facture_pdf(nom_fichier: str) -> dict:
    """Lit une facture PDF et renvoie uniquement les champs utiles aux contrôles (jamais le texte brut).

    Args:
        nom_fichier: nom du fichier PDF de la facture, sans chemin (exemple : "FAC-07.pdf").
    """
    chemin, erreur = trouver_facture(nom_fichier)            # vérifie et construit le chemin
    if erreur:                                               # fichier refusé ou introuvable
        return {"erreur": erreur}

    try:                                                     # un PDF abîmé peut faire planter la lecture
        lecteur = PdfReader(chemin)                          # ouvre le PDF
        texte = "\n".join(page.extract_text() or "" for page in lecteur.pages)  # le texte de toutes les pages
    except Exception as e:                                   # attrape toute erreur de lecture
        return {"erreur": f"PDF illisible ({nom_fichier}) : {e}"}

    resultat = {"fichier": nom_fichier}                      # le dictionnaire renvoyé, rempli champ par champ

    lignes = [ligne.strip() for ligne in texte.splitlines() if ligne.strip()]  # les lignes non vides du texte
    resultat["fournisseur"] = lignes[0] if lignes else None  # la 1re ligne de la liste lignes, ou None si la liste est vide

    for champ, motif in MOTIFS.items():                      # pour chaque champ et son motif
        trouve = re.search(motif, texte)                     # cherche le motif dans le texte
        resultat[champ] = trouve.group(1).strip() if trouve else None  # group(1) = la partie capturée

    if resultat["iban"]:                                     # si un IBAN a été trouvé
        resultat["iban"] = resultat["iban"].replace(" ", "") # on le renvoie sans espaces

    for champ in CHAMPS_MONTANTS:                            # pour chaque montant
        if resultat[champ] is not None:                      # seulement s'il a été trouvé
            resultat[champ] = texte_en_montant(resultat[champ])

    resultat["champs_manquants"] = [champ for champ, valeur in resultat.items() if valeur is None]  # la liste des champs dont la valeur est None
    return resultat


if __name__ == "__main__":                       # vrai seulement si on lance ce fichier directement
    for numero in range(1, 12):                  # de 1 à 11
        print(lire_facture_pdf(f"FAC-{numero:02d}.pdf"))  # :02d = sur 2 chiffres (01, 02...)
    print()
    for essai in ["FAC-99.pdf", "../corrige.csv", "../../.env", "../fournisseurs.csv"]:  # tentatives à refuser
        print(essai, "->", lire_facture_pdf(essai))