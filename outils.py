"""Outils de contrôle des factures (étape 3) :
lire_facture_pdf, verifier_iban, detecter_doublons, verifier_montants, verifier_registre."""

import csv                                      # module standard pour lire les fichiers CSV
import re                                       # module standard des expressions régulières (motifs de recherche dans un texte)
import unicodedata                              # module standard pour manipuler les caractères (ici : retirer les accents)
from datetime import datetime                   # module standard pour manipuler des dates et des heures
from pathlib import Path                        # module standard pour construire des chemins de fichiers

from pypdf import PdfReader                     # lit le texte d'un fichier PDF
from smolagents import tool                     # le décorateur qui transforme une fonction en outil pour l'agent

DOSSIER_FACTURES = (Path(__file__).parent / "data" / "factures").resolve()  # le SEUL dossier lisible, en chemin absolu
FICHIER_FOURNISSEURS = Path(__file__).parent / "data" / "fournisseurs.csv"  # le fichier maître des fournisseurs
JOURNAL_RECEPTION = Path(__file__).parent / "data" / "journal_reception.csv"  # date d'arrivée de chaque facture (simule l'ERP)
REGISTRE_ENTREPRISES = Path(__file__).parent / "data" / "registre_entreprises.csv"  # registre officiel simulé (type Sirene)
TAUX_TVA_VALIDES = [20.0, 10.0, 5.5, 2.1]       # taux de TVA en vigueur en France
TOLERANCE = 0.01                                # écart toléré (1 centime) pour absorber les arrondis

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


# ---------------------------------------------------------------------------
# Outil 1 : lire_facture_pdf
# ---------------------------------------------------------------------------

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
    nettoye = texte.replace("€", "").replace(" ", "")        # retire le signe euro et les espaces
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
    resultat["fournisseur"] = lignes[0] if lignes else None  # le fournisseur = la 1re ligne (None si texte vide)

    for champ, motif in MOTIFS.items():                      # pour chaque champ et son motif
        trouve = re.search(motif, texte)                     # cherche le motif dans le texte
        resultat[champ] = trouve.group(1).strip() if trouve else None  # group(1) = la partie capturée

    if resultat["iban"]:                                     # si un IBAN a été trouvé
        resultat["iban"] = resultat["iban"].replace(" ", "") # on le renvoie sans espaces

    for champ in CHAMPS_MONTANTS:                            # pour chaque montant
        if resultat[champ] is not None:                      # seulement s'il a été trouvé
            resultat[champ] = texte_en_montant(resultat[champ])

    resultat["champs_manquants"] = [champ for champ, valeur in resultat.items() if valeur is None]  # champs non trouvés
    return resultat


# ---------------------------------------------------------------------------
# Outil 2 : verifier_iban
# ---------------------------------------------------------------------------

def normaliser_iban(iban: str) -> str:
    """Fonction interne : retire les espaces et met en majuscules ('fr76 1254...' -> 'FR761254...')."""
    return iban.replace(" ", "").upper()


def cle_iban_valide(iban: str) -> bool:
    """Fonction interne : contrôle la clé d'un IBAN (méthode officielle dite « modulo 97 »)."""
    reorganise = iban[4:] + iban[:4]                         # déplace les 4 premiers caractères (pays + clé) à la fin
    en_chiffres = "".join(str(int(c, 36)) for c in reorganise)  # int(c, 36) : un chiffre reste lui-même, A=10, B=11 ... Z=35
    return int(en_chiffres) % 97 == 1                        # valide si le reste de la division par 97 vaut 1


def iban_reference(siren: str):
    """Fonction interne : renvoie l'IBAN du fichier maître pour ce SIREN, ou None si le fournisseur est inconnu."""
    with open(FICHIER_FOURNISSEURS, encoding="utf-8", newline="") as f:  # ouvre le fichier maître en lecture
        for ligne in csv.DictReader(f):                      # chaque ligne devient un dictionnaire
            if ligne["siren"] == siren:                      # le fournisseur est identifié par son SIREN, pas par son nom
                return normaliser_iban(ligne["iban"])        # l'IBAN de référence, sans espaces
    return None                                              # SIREN absent du fichier maître


def controler_iban(iban: str, siren: str) -> dict:
    """Fonction interne : contrôle un IBAN (format, clé, comparaison avec le fichier maître).
    Ne corrige jamais un IBAN : toute anomalie impose une validation humaine.
    iban : l'IBAN lu sur la facture (avec ou sans espaces) ; siren : le SIREN du fournisseur, pour retrouver l'IBAN de référence.
    """
    iban = normaliser_iban(iban or "")                       # « or "" » : un IBAN absent devient un texte vide
    anomalies = []                                           # la liste des problèmes trouvés

    format_valide = (re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban) is not None  # 2 lettres, 2 chiffres, puis 11 à 30 caractères
                     and (not iban.startswith("FR") or len(iban) == 27))  # un IBAN français fait exactement 27 caractères
    if not format_valide:
        anomalies.append("IBAN absent ou de format invalide.")

    cle_valide = format_valide and cle_iban_valide(iban)     # la clé n'est testée que si le format est bon
    if format_valide and not cle_valide:
        anomalies.append("Clé de contrôle invalide : IBAN mal saisi ou falsifié.")

    reference = iban_reference(siren)                        # l'IBAN attendu pour ce fournisseur
    if reference is None:                                    # fournisseur absent du fichier maître
        identique = None                                     # None = comparaison impossible
        anomalies.append("Fournisseur absent du fichier maître : aucun IBAN de référence.")
    else:
        identique = iban == reference                        # True si les deux IBAN sont les mêmes
        if not identique:
            anomalies.append("IBAN différent du fichier maître : risque de fraude au changement de coordonnées bancaires.")

    return {                                                 # le strict nécessaire, et JAMAIS l'IBAN de référence
        "format_valide": format_valide,
        "cle_valide": cle_valide,
        "identique_fichier_maitre": identique,
        "anomalies": anomalies,
        "validation_humaine": len(anomalies) > 0,            # True dès qu'il y a au moins une anomalie
    }


@tool
def verifier_iban(nom_fichier: str) -> dict:
    """Contrôle l'IBAN d'une facture : format, clé de contrôle, et comparaison avec le fichier maître des fournisseurs.
    Ne corrige jamais un IBAN : toute anomalie impose une validation humaine.

    Args:
        nom_fichier: nom du fichier PDF de la facture, sans chemin (exemple : "FAC-05.pdf").
    """
    facture = lire_facture_pdf(nom_fichier)                  # l'outil lit lui-même la facture : le modèle ne recopie jamais l'IBAN
    if "erreur" in facture:                                  # fichier refusé, introuvable ou illisible
        return facture
    return controler_iban(facture["iban"], facture["siren"]) # le contrôle porte sur les valeurs exactes du PDF


# ---------------------------------------------------------------------------
# Outil 3 : detecter_doublons
# ---------------------------------------------------------------------------

def dates_reception() -> dict:
    """Fonction interne : lit le journal de réception et renvoie {nom du fichier: date et heure d'arrivée}."""
    with open(JOURNAL_RECEPTION, encoding="utf-8", newline="") as f:  # ouvre le journal en lecture
        return {ligne["fichier"]: datetime.strptime(ligne["date_reception"], "%Y-%m-%d %H:%M")  # texte -> vraie date
                for ligne in csv.DictReader(f)}              # une entrée par facture reçue


@tool
def detecter_doublons(nom_fichier: str) -> dict:
    """Cherche si une facture est le doublon d'une facture reçue AVANT elle (date du journal de réception).
    Doublon certain : même fournisseur (SIREN) et même numéro de facture.
    Doublon probable : même fournisseur, même montant TTC et même date, mais numéro différent.

    Args:
        nom_fichier: nom du fichier PDF de la facture à contrôler, sans chemin (exemple : "FAC-04.pdf").
    """
    chemin, erreur = trouver_facture(nom_fichier)            # même barrière de sécurité que lire_facture_pdf
    if erreur:                                               # fichier refusé ou introuvable
        return {"erreur": erreur}

    facture = lire_facture_pdf(nom_fichier)                  # l'outil lit lui-même la facture : il ne dépend pas de valeurs recopiées par le modèle
    if "erreur" in facture:                                  # PDF illisible
        return facture
    if facture["siren"] is None:                             # sans SIREN, impossible d'identifier le fournisseur
        return {"nombre_doublons": None, "anomalies": ["SIREN absent : recherche de doublons impossible."],
                "validation_humaine": True}

    anomalies = []                                           # la liste des doublons trouvés
    journal = dates_reception()                              # date d'arrivée de chaque facture
    recue_le = journal.get(chemin.name)                      # date d'arrivée de CETTE facture (None si absente du journal)
    if recue_le is None:                                     # une facture non enregistrée à l'arrivée est en soi une anomalie
        anomalies.append("Facture absente du journal de réception : comparée par prudence à toutes les autres.")

    for autre_pdf in sorted(DOSSIER_FACTURES.glob("*.pdf")): # chaque PDF du dossier, quel que soit son nom
        if autre_pdf == chemin:                              # on ne compare pas la facture à elle-même
            continue                                         # continue = passe directement au fichier suivant
        autre_recue_le = journal.get(autre_pdf.name)         # date d'arrivée de l'autre facture
        if recue_le and autre_recue_le and autre_recue_le >= recue_le:  # l'autre est arrivée APRÈS (ou en même temps) :
            continue                                         # c'est elle qui sera signalée comme doublon, pas celle-ci
        autre = lire_facture_pdf(autre_pdf.name)             # lit l'autre facture
        if "erreur" in autre or autre["siren"] != facture["siren"]:  # illisible, ou autre fournisseur
            continue                                         # pas un doublon possible

        if facture["numero"] and autre["numero"] == facture["numero"]:   # même fournisseur + même numéro
            anomalies.append(f"Doublon certain : même fournisseur et même numéro ({facture['numero']}) que {autre_pdf.name}, reçue avant.")
        elif (facture["total_ttc"] is not None and autre["total_ttc"] == facture["total_ttc"]
              and autre["date"] == facture["date"]):         # même fournisseur + même TTC + même date
            anomalies.append(f"Doublon probable : même fournisseur, même montant TTC et même date que {autre_pdf.name} (reçue avant), "
                             f"mais numéro différent.")

    return {                                                 # le strict nécessaire
        "nombre_doublons": sum(a.startswith("Doublon") for a in anomalies),  # compte seulement les lignes « Doublon... »
        "anomalies": anomalies,
        "validation_humaine": len(anomalies) > 0,            # True dès qu'un doublon est trouvé
    }


# ---------------------------------------------------------------------------
# Outil 4 : verifier_montants
# ---------------------------------------------------------------------------

@tool
def verifier_montants(nom_fichier: str) -> dict:
    """Contrôle les montants d'une facture : taux de TVA autorisé, TVA = HT x taux, et TTC = HT + TVA.
    Une erreur de montant impose de demander une facture rectificative au fournisseur.

    Args:
        nom_fichier: nom du fichier PDF de la facture, sans chemin (exemple : "FAC-07.pdf").
    """
    facture = lire_facture_pdf(nom_fichier)                  # l'outil lit lui-même la facture : aucun montant recopié par le modèle
    if "erreur" in facture:                                  # fichier refusé, introuvable ou illisible
        return facture

    manquants = [c for c in CHAMPS_MONTANTS if facture[c] is None]  # les montants introuvables dans le PDF
    if manquants:                                            # sans tous les montants, aucun calcul n'est fiable
        return {"anomalies": [f"Montants introuvables sur la facture : {', '.join(manquants)}."],
                "rectification_requise": False,
                "validation_humaine": True}                  # un humain doit regarder le PDF

    ht, taux = facture["total_ht"], facture["taux_tva"]      # les valeurs exactes lues dans le PDF
    tva, ttc = facture["tva"], facture["total_ttc"]
    anomalies = []                                           # la liste des problèmes trouvés

    if taux not in TAUX_TVA_VALIDES:                         # contrôle 1 : le taux existe-t-il ?
        anomalies.append(f"Taux de TVA invalide : {taux} % (autorisés : 20, 10, 5,5 ou 2,1 %).")
    if abs(ht * taux / 100 - tva) > TOLERANCE:               # contrôle 2 : TVA = HT x taux ? (abs = écart sans le signe)
        anomalies.append(f"TVA incorrecte : {tva:.2f} € au lieu de {ht * taux / 100:.2f} €.")
    if abs(ht + tva - ttc) > TOLERANCE:                      # contrôle 3 : TTC = HT + TVA ?
        anomalies.append(f"Total TTC incohérent : {ttc:.2f} € au lieu de {ht + tva:.2f} €.")

    return {                                                 # le strict nécessaire
        "anomalies": anomalies,
        "rectification_requise": len(anomalies) > 0,         # une erreur de montant : on demande une facture rectificative
        "validation_humaine": False,                         # les montants sont lisibles : pas besoin d'un humain pour ce contrôle
    }


# ---------------------------------------------------------------------------
# Outil 5 : verifier_registre
# ---------------------------------------------------------------------------

def cle_siren_valide(siren: str) -> bool:
    """Fonction interne : contrôle la clé d'un SIREN (algorithme de Luhn)."""
    total = 0                                                # somme selon l'algorithme de Luhn
    for position, chiffre in enumerate(reversed(siren)):     # on parcourt les chiffres en partant de la droite
        n = int(chiffre)                                     # le chiffre en nombre
        if position % 2 == 1:                                # un chiffre sur deux est doublé
            n = n * 2
            if n > 9:                                        # si le double dépasse 9, on retire 9
                n = n - 9
        total += n                                           # on cumule
    return total % 10 == 0                                   # valide si le total est un multiple de 10


def normaliser_nom(nom: str) -> str:
    """Fonction interne : met un nom sous une forme comparable ('Société  Ardanne' -> 'SOCIETE ARDANNE')."""
    sans_accents = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()  # retire les accents
    return " ".join(sans_accents.upper().split())            # majuscules, et un seul espace entre les mots


def chercher_au_registre(siren: str):
    """Fonction interne : renvoie la fiche du registre pour ce SIREN, ou None s'il n'y figure pas."""
    with open(REGISTRE_ENTREPRISES, encoding="utf-8", newline="") as f:  # ouvre le registre en lecture
        for ligne in csv.DictReader(f):                      # chaque ligne devient un dictionnaire
            if ligne["siren"] == siren:                      # recherche par SIREN, l'identifiant officiel
                return ligne
    return None                                              # SIREN inconnu du registre


@tool
def verifier_registre(nom_fichier: str) -> dict:
    """Vérifie le fournisseur d'une facture dans le registre officiel des entreprises :
    clé du SIREN, présence au registre, entreprise active ou cessée, et cohérence du nom avec le nom officiel.

    Args:
        nom_fichier: nom du fichier PDF de la facture, sans chemin (exemple : "FAC-09.pdf").
    """
    facture = lire_facture_pdf(nom_fichier)                  # l'outil lit lui-même la facture
    if "erreur" in facture:                                  # fichier refusé, introuvable ou illisible
        return facture

    siren = facture["siren"]                                 # l'identifiant du fournisseur lu dans le PDF
    if siren is None:                                        # sans SIREN, aucune vérification possible
        return {"present_au_registre": None, "etat": None,  # None = vérification impossible
                "anomalies": ["SIREN absent de la facture : fournisseur impossible à vérifier."],
                "validation_humaine": True}
    if not cle_siren_valide(siren):                          # un SIREN à clé fausse : erreur de saisie ou faux numéro
        return {"present_au_registre": None, "etat": None,
                "anomalies": [f"SIREN {siren} invalide (clé de contrôle fausse)."], "validation_humaine": True}

    fiche = chercher_au_registre(siren)                      # la fiche officielle de l'entreprise
    if fiche is None:                                        # l'entreprise n'existe pas au registre
        return {"present_au_registre": False, "etat": None,  # False = cherché, mais pas trouvé
                "anomalies": [f"SIREN {siren} absent du registre des entreprises : fournisseur inconnu."],
                "validation_humaine": True}

    anomalies = []                                           # la liste des problèmes trouvés
    if fiche["etat"] != "Actif":                             # entreprise cessée (radiée)
        anomalies.append(f"Entreprise cessée au registre depuis le {fiche['date_cessation']} : "
                         f"elle ne devrait plus facturer.")
    if normaliser_nom(facture["fournisseur"] or "") != normaliser_nom(fiche["denomination"]):  # nom lu ≠ nom officiel
        anomalies.append("Le nom du fournisseur sur la facture ne correspond pas au nom officiel associé à ce SIREN.")

    return {                                                 # le strict nécessaire
        "present_au_registre": True,
        "etat": fiche["etat"],                               # "Actif" ou "Cessé"
        "anomalies": anomalies,
        "validation_humaine": len(anomalies) > 0,            # True dès qu'il y a au moins une anomalie
    }


if __name__ == "__main__":                       # vrai seulement si on lance ce fichier directement
    for numero in range(1, 12):                  # de 1 à 11
        print(lire_facture_pdf(f"FAC-{numero:02d}.pdf"))  # :02d = sur 2 chiffres (01, 02...)
    print()
    for essai in ["FAC-99.pdf", "../corrige.csv", "../../.env", "../fournisseurs.csv"]:  # tentatives à refuser
        print(essai, "->", lire_facture_pdf(essai))
    print()
    for numero in range(1, 12):                  # test de verifier_iban sur les 11 factures
        nom = f"FAC-{numero:02d}.pdf"            # le nom du fichier
        print(nom, "->", verifier_iban(nom))     # l'outil lit lui-même la facture, puis contrôle son IBAN
    print()
    for numero in range(1, 12):                  # test de detecter_doublons sur les 11 factures
        nom = f"FAC-{numero:02d}.pdf"            # le nom du fichier
        print(nom, "->", detecter_doublons(nom))
    print()
    for numero in range(1, 12):                  # test de verifier_montants sur les 11 factures
        nom = f"FAC-{numero:02d}.pdf"            # le nom du fichier
        print(nom, "->", verifier_montants(nom))
    print()
    for numero in range(1, 12):                  # test de verifier_registre sur les 11 factures
        nom = f"FAC-{numero:02d}.pdf"            # le nom du fichier
        print(nom, "->", verifier_registre(nom))