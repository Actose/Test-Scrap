# Test-Scrap

Petit projet de scraping pour récupérer et tester des données (prototype).

## Description
Test-Scrap est un dépôt minimal pour expérimenter des scripts de scraping (ex. Scrapy, requests, Puppeteer/Playwright). Ce README contient les commandes d'installation, d'exécution et les bonnes pratiques pour contribuer.

## Fonctionnalités
- Collecte de données depuis des pages web
- Normalisation basique des résultats
- Exemples de scripts et configuration

## Prérequis
- Python 3.8+ pour les exemples Python
- Node.js 14+ pour les exemples basés sur Puppeteer/Playwright
- Git pour la gestion du code

## Installation (local)
1. Cloner le dépôt :
```bash
git clone https://github.com/Actose/Test-Scrap.git
cd Test-Scrap
```
2. (Python) Créer un environnement virtuel et installer les dépendances :
```bash
python -m venv .venv
source .venv/bin/activate    # macOS / Linux
# .venv\Scripts\activate     # Windows PowerShell
pip install -r requirements.txt
```
3. (Node) Installer les dépendances :
```bash
npm install
```

## Usage
- Exemple Python :
```bash
python scripts/scrape_example.py --url "https://example.com"
```
- Exemple Node :
```bash
node scripts/scrape_example.js --url "https://example.com"
```

(Remplacez les chemins par ceux présents dans le dépôt une fois que vous ajoutez les scripts.)

## Configuration
- Utiliser un fichier `.env` pour stocker les variables sensibles (API keys, etc.). NE PAS committer `.env`.
- Respecter le `robots.txt` et les conditions d'utilisation des sites scrappés.
- Ajouter des délais et randomiser les user-agents pour réduire la charge sur les serveurs cibles.

## Tests
- Ajouter des tests unitaires dans `tests/` et lancer :
```bash
pytest
# ou
npm test
```

## Contribuer
Contributions bienvenues :
- Ouvrez une issue pour discuter d'une fonctionnalité ou d'un bug
- Forkez, créez une branche, puis un pull request
- Respectez les bonnes pratiques et documentez vos modifications

## Licence
Ce projet est sous licence MIT — voir le fichier `LICENSE` pour les détails.

## Contact
Auteur : Actose
