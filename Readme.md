# Indeed Scraper - Apify Actor

Scraper Indeed avec anti-détection avancé pour extraire des offres d'emploi.

## Description
Ce projet est un Apify Actor qui permet d'extraire des offres d'emploi depuis Indeed.fr avec des techniques anti-détection avancées pour contourner les barrières anti-bot.

## Fonctionnalités
- ✅ **Proxies résidentiels rotatifs** (nouvelle IP par page)
- ✅ **Warmup sur homepage** avant chaque recherche
- ✅ **Simulation comportement humain** (mouvements souris, scroll aléatoires)
- ✅ **Gestion des challenges** (détection et résolution automatique)
- ✅ **Retry automatique** avec backoff exponentiel (3 tentatives par page)
- ✅ **Stealth avancé** (webdriver masqué, fingerprinting, etc.)
- ✅ **Parse local sans proxy** pour optimiser les coûts
- ✅ **Extraction robuste** (titre, entreprise, localisation, salaire, URL)

## Prérequis
- Compte Apify (gratuit ou payant)
- Proxies résidentiels Apify (ou configuration proxy externe)
- Python 3.11+ (pour développement local)

## Structure du projet
```
Test-Scrap/
├── .actor/
│   ├── actor.json          # Configuration de l'actor
│   ├── input_schema.json   # Schéma des paramètres d'entrée
│   └── Dockerfile          # Image Docker
├── src/
│   ├── __init__.py
│   └── __main__.py         # Code principal du scraper
├── requirements.txt        # Dépendances Python
└── Readme.md              # Ce fichier
```

## Installation et déploiement

### Sur Apify Platform (recommandé)
1. **Créer un nouvel Actor** sur [Apify Console](https://console.apify.com/)
2. **Uploader les fichiers** ou connecter votre repository GitHub
3. **Build** l'actor
4. **Configurer les proxies résidentiels** dans les settings
5. **Lancer** l'actor avec les paramètres souhaités

### Test local (développement)
```bash
# Cloner le dépôt
git clone https://github.com/Actose/Test-Scrap.git
cd Test-Scrap

# Créer un environnement virtuel
python -m venv .venv
source .venv/bin/activate    # macOS / Linux
# .venv\Scripts\activate     # Windows

# Installer les dépendances
pip install -r requirements.txt
playwright install chromium

# Configurer l'API token Apify
export APIFY_TOKEN="votre_token_ici"

# Lancer le scraper
python -m src
```

## Usage

### Paramètres d'entrée
```json
{
  "query": "Comptable",
  "location": "Toulouse",
  "limit": 100
}
```

- **query** (string) : Mots-clés de recherche (ex: "Comptable", "Développeur Python")
- **location** (string) : Ville ou région (ex: "Toulouse", "Paris", "Lyon")
- **limit** (integer) : Nombre maximum d'offres à extraire (1-500)

### Résultats
Chaque offre extraite contient :
```json
{
  "title": "Comptable H/F",
  "company": "Entreprise XYZ",
  "location": "Toulouse (31)",
  "salary": "28 000 € - 32 000 € par an",
  "url": "https://fr.indeed.com/viewjob?jk=..."
}
```

## Améliorations techniques

### Anti-détection
- **Stealth JavaScript** : Masquage de webdriver, fingerprinting réaliste
- **User agents rotatifs** : 3 agents différents pour Windows, Mac, Linux
- **Viewports variables** : Résolutions d'écran aléatoires
- **Headers HTTP réalistes** : Accept, sec-ch-ua, etc.
- **Géolocalisation** : Coordonnées GPS de Toulouse

### Comportement humain
- **Mouvements de souris** : 2-4 mouvements aléatoires par page
- **Scroll naturel** : 2-4 scrolls avec vitesses variables
- **Délais réalistes** : 1-3s entre actions, 3-6s entre pages
- **Cookies** : Acceptation automatique du bandeau

### Gestion des challenges
- **Détection automatique** : Titre de page "Un instant..."
- **Attente active** : Jusqu'à 60s avec simulation d'activité
- **Retry intelligent** : 3 tentatives avec backoff exponentiel (5s, 10s, 20s)

### Optimisation
- **Fetch/Parse séparé** : Collecte avec proxy → Parse local sans proxy
- **Blocage ressources** : Images (70%), fonts, media
- **Batch processing** : Extraction parallèle sur plusieurs pages HTML

## Limitations et considérations

### Taux de succès
- Le taux de succès dépend de la qualité des proxies résidentiels
- Indeed détecte activement les bots, certaines requêtes peuvent échouer
- Le système de retry permet de récupérer 70-90% des pages en moyenne

### Coûts
- **Proxies résidentiels** : ~$0.005-0.01 par page (variable selon le fournisseur)
- **Compute** : ~$0.001-0.002 par page sur Apify
- **Total** : ~$0.50-1.00 pour 100 jobs

### Légalité et éthique
⚠️ **Important** :
- Respectez les conditions d'utilisation d'Indeed
- N'abusez pas du scraping (délais entre requêtes)
- Utilisez les données de manière responsable
- Le scraping peut être interdit dans certaines juridictions

## Troubleshooting

### Problème : 403 Forbidden
- **Solution** : Augmenter les délais entre pages (`PAGE_DELAY_MIN/MAX`)
- Vérifier que les proxies résidentiels sont bien configurés
- Essayer de réduire le nombre de pages simultanées

### Problème : Timeouts fréquents
- **Solution** : Augmenter `GOTO_TIMEOUT` et `CHALLENGE_TIMEOUT`
- Vérifier la qualité du proxy (latence)
- Essayer un autre pays pour les proxies

### Problème : Challenges non résolus
- **Solution** : Augmenter `CHALLENGE_TIMEOUT` à 90-120s
- Ajouter plus de mouvements souris/scroll pendant l'attente
- Certains challenges peuvent nécessiter intervention manuelle

## Améliorations futures
- [ ] Support multi-pays (indeed.com, indeed.co.uk, etc.)
- [ ] Extraction des détails de job (description complète)
- [ ] Export CSV/Excel
- [ ] Webhooks pour notifications
- [ ] Dashboard de monitoring

## Contribuer
Contributions bienvenues :
- Ouvrez une issue pour discuter d'une fonctionnalité ou d'un bug
- Forkez, créez une branche, puis un pull request
- Respectez les bonnes pratiques et documentez vos modifications

## Licence
Ce projet est sous licence MIT — voir le fichier `LICENSE` pour les détails.

## Contact
- **Auteur** : Actose
- **GitHub** : [https://github.com/Actose/Test-Scrap](https://github.com/Actose/Test-Scrap)

---

⭐ Si ce projet vous aide, n'hésitez pas à mettre une étoile sur GitHub!
