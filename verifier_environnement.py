"""Vérifie que l'environnement du projet S9 est prêt : paquets, clé Groq, modèle."""

import os                                    # module standard pour lire les variables d'environnement
import sys                                   # module standard : infos sur le Python en cours d'exécution
from importlib.metadata import version, PackageNotFoundError  # lit la version d'un paquet installé

from dotenv import load_dotenv               # outil qui lit le fichier .env
from litellm import completion               # le connecteur multi-fournisseurs (installé avec smolagents)

MODELE = "groq/qwen/qwen3.8-27b"             # "groq/" = fournisseur, puis le nom du modèle
PAQUETS = ["smolagents", "litellm", "python-dotenv", "pypdf", "reportlab"]  # paquets attendus dans ce projet

print("Python utilisé :", sys.executable)    # doit contenir S9_controle_factures/.venv : bon environnement

for paquet in PAQUETS:                       # passe en revue chaque paquet attendu
    try:                                     # on essaie de lire sa version...
        print(f"OK      {paquet} {version(paquet)}")       # ... et on l'affiche si le paquet est là
    except PackageNotFoundError:             # le paquet n'est pas installé dans ce .venv
        print(f"ERREUR  {paquet} absent : lance pip install {paquet}")

load_dotenv()                                # charge les variables du fichier .env
cle = os.getenv("GROQ_API_KEY")              # lit la clé (None si elle est absente)
if not cle:                                  # pas de clé : inutile d'appeler le modèle
    print("ERREUR  GROQ_API_KEY introuvable : vérifie le fichier .env")
    sys.exit(1)                              # arrête le script ici
print(f"OK      clé trouvée (commence par {cle[:4]}...)")  # 4 caractères seulement : on n'affiche jamais une clé entière

try:                                         # l'appel réseau peut échouer : on le protège
    reponse = completion(                    # envoie une requête au modèle
        model=MODELE,                        # le modèle retenu pour le projet
        messages=[{"role": "user", "content": "Réponds seulement : OK"}],  # un message minimal
        timeout=60,                          # abandonne après 60 s au lieu d'attendre indéfiniment
    )
    texte = str(reponse.choices[0].message.content)        # le texte de la réponse
    print("OK      modèle joignable, réponse :", texte[:200])  # 200 caractères maximum, pour rester lisible
except Exception as erreur:                  # attrape toute erreur : réseau, clé, quota...
    print("ERREUR  appel au modèle impossible :", erreur)
    print("        Si l'erreur mentionne 403 : coupe le VPN.")