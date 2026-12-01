# 📡 Radar Stages Tech

Surveille toutes les 15 minutes les sites carrières d'environ 160 boîtes : start-ups / scale-ups de la French Tech, licornes IA (Mistral, Poolside, ElevenLabs, DeepL, Perplexity…), paiement (Lyra, SumUp, Adyen, Stripe…) et Big Tech (Amazon, Salesforce, Datadog, Spotify…). Pour chaque nouveau **stage business** en Europe (sales, bizdev, bizops/stratégie, product/projet, marketing/growth, finance, ops, data analyst), tu reçois une notification Telegram.

Fork de [radar-stages](https://github.com/27Tag999/radar-stages), réorienté de la finance vers la tech pour une césure EDHEC (P1 en start-up, P2 en Big Tech).

- 🔔 **Telegram** : une notification par scan, rangée en 🚀 Start-ups / 🏢 Big Tech, avec l'éligibilité de chaque offre
- 📊 **Site** (GitHub Pages) : Accueil · Start-ups (filtres par secteur : SaaS, Fintech, IA, Marketplace, HealthTech…) · Big Tech · Toutes les offres · **Candidatures** · Contacts · Boîtes · Stats
- 📋 **Candidatures** : tableau de suivi (À postuler → Postulé → Test → Entretien → Offre / Refus), bouton « Suivre » / « J'ai postulé » sur chaque offre, export et import Excel, lien vers ton Google Sheet
- 🔗 **Welcome to the Jungle / LinkedIn** : liens de recherche prêts à l'emploi pour chaque boîte et chaque métier (WTTJ interdit la lecture automatique, donc pas de scan)
- ✅ **Éligibilité** selon ton profil (`config.json` → `profile`)
- 🔒 **Pas de connexion** : candidatures et contacts sont enregistrés dans ton navigateur (pense à exporter en Excel de temps en temps)
- 💸 **0 €** : GitHub Actions + cron-job.org

---

## Installation (≈ 20 minutes, une seule fois)

Prérequis sur ton PC : [Python](https://www.python.org/downloads/windows/) (cocher « Add python.exe to PATH ») et [Git](https://git-scm.com/download/win) ou [GitHub Desktop](https://desktop.github.com/).

### 1. Créer ton bot Telegram
1. Dans Telegram, ouvre **@BotFather** (badge bleu) → `/newbot` → un nom (`Radar Stages Tech`) → un identifiant qui finit par `bot`.
2. BotFather te donne un **token** (`7123456789:AAH...`). Garde-le pour toi.
3. Ouvre ton bot et appuie sur **Démarrer**.
4. Dans PowerShell, dans le dossier du projet :
   ```powershell
   python -m radar telegram 7123456789:AAH...
   ```
   Tu reçois « ✅ Radar Stages Tech est bien connecté » et PowerShell affiche ton **TELEGRAM_CHAT_ID**.

### 2. Donner les clés Telegram à GitHub
Sur github.com, dans ton dépôt : **Settings → Secrets and variables → Actions → New repository secret**
- `TELEGRAM_BOT_TOKEN` = ton token
- `TELEGRAM_CHAT_ID` = ton chat id

### 3. Activer le site et les Actions (désactivés par défaut sur un fork)
- **Settings → Pages** → Source « Deploy from a branch » → `main` / `/docs` → Save. Ton site : `https://27tag999.github.io/radar-stages/`
- Onglet **Actions** → *I understand my workflows, go ahead and enable them* → **Radar Stages** → **Run workflow**. Après ~3 minutes : message « 📡 Radar Stages Tech activé ! ».

### 4. Scan toutes les 15 minutes avec cron-job.org
GitHub seul lance ses tâches planifiées en retard. On le fait déclencher par cron-job.org :
1. github.com → photo de profil → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**. Accès : *Only select repositories* → `radar-stages`. Permissions : **Actions : Read and write**. Copie le token.
2. Sur [cron-job.org](https://cron-job.org) (gratuit) → *Create cronjob* :
   - URL : `https://api.github.com/repos/27Tag999/radar-stages/actions/workflows/radar.yml/dispatches`
   - Toutes les 15 minutes
   - *Advanced* → méthode **POST**, body `{"ref":"main"}`
   - En-têtes : `Authorization: Bearer TON_TOKEN`, `Accept: application/vnd.github+json`

---

## Utilisation au quotidien

| Je veux… | Comment |
|---|---|
| Ajouter / retirer une boîte | `companies.csv`. `cible = 1` = onglet Big Tech, sinon Start-ups. `source = manuel` = pas lisible automatiquement (liste « À vérifier toi-même »). Pour trouver la plateforme d'une boîte : `python research/probe_slugs.py noms.txt sortie.json` |
| Changer de secteur une boîte | colonne `category` de `companies.csv` |
| Mettre à jour mon profil (dates de césure, langues) | `config.json` → `profile` |
| Recevoir aussi les notifications pour le reste de l'Europe | `config.json` → `notify_regions` : ajouter `"Europe (autre)"` (par défaut : France, Royaume-Uni/Irlande et lieu non précisé) |
| Changer l'heure du résumé Telegram du matin | `config.json` → `digest_hour` (8 par défaut, heure de Paris) |
| Installer le site comme une appli | Sur téléphone : ouvrir le site → menu du navigateur → « Ajouter à l'écran d'accueil » (iPhone : bouton Partager dans Safari) |
| Afficher mon prénom sur l'accueil | `config.json` → `first_name` |
| Lancer un scan tout de suite | github.com → Actions → Radar Stages → Run workflow |
| Tester en local | `python -m radar test` (toutes les sources) ou `python -m radar test Qonto Amazon` |
| Sauvegarder mes candidatures | onglet Candidatures → **Exporter Excel** (le fichier se réimporte avec **Importer**, aussi depuis le Google Sheet exporté en .xlsx) |

**Stage business (onglets Start-ups / Big Tech)** = stage en sales, business development, bizops / stratégie / chief of staff, product / projet, marketing / growth, finance, customer success / ops ou data analyst, situé en Europe. **Les autres stages** (ingénierie, design, juridique, RH, hors Europe) sont dans *Toutes les offres*. Les alternances sont ignorées (incompatibles avec une césure).

## Sources

- **Plateformes de recrutement des boîtes** (`companies.csv`) : Ashby, Lever, Greenhouse, Teamtailor, Recruitee, SmartRecruiters, Workday, plus l'API d'Amazon.
- **À vérifier toi-même** : Google, Meta, Apple, Microsoft, Mistral AI, Revolut, Agicap, Pigment… (sites non lisibles). L'onglet Boîtes donne pour chacune le site carrières + une recherche WTTJ + une recherche LinkedIn. Crée des alertes e-mail sur WTTJ et LinkedIn.
- Non scannés : Welcome to the Jungle, LinkedIn, JobTeaser (interdisent les robots ou demandent une connexion).

## Comment ça marche

À chaque scan, le radar lit chaque source, garde les stages (`radar/classify.py`), les range par métier et par onglet (`radar/sections.py`), lit la description pour l'éligibilité (`radar/details.py`) et compare avec `data/state.json` : une offre jamais vue = notification. Une offre absente 3 scans de suite = « fermée ». Si une boîte change de site, elle apparaît dans *Stats → Sources en panne* : corrige sa ligne dans `companies.csv` (ou demande à Claude).
