# 📡 Radar Stages

Surveille toutes les 15 minutes les sites carrières de ~150 banques, boutiques M&A, fonds de PE / dette privée (+ YourFinanceJob, eFinancialCareers, TrackR, L3vlUp) et t'envoie une notification Telegram pour **chaque nouvelle offre de stage**.

- 🔔 **Une notification par scan** avec toutes les nouveautés, rangées en 🎯 Mes cibles / Petites boîtes / Autres, et l'éligibilité de chaque offre
- 📊 **Site** (https://adrien2712.github.io/radar-stages/) : Accueil · Mes cibles (Investment Banking / M&A / Private Equity) · Petites boîtes · Toutes les offres · Springs · Contacts · Mon suivi · Stats
- 📄 **Page par offre** : résumé (missions, profil, processus), check d'éligibilité point par point, description complète
- ✅ **Éligibilité** selon ton profil (`config.json` → `profile`) : éligibles et « à vérifier » en premier, non éligibles rangées à part
- 🔒 **Contacts et Mon suivi** : jamais dans le dépôt public. Stockés dans ta base Supabase privée (synchro Mac / téléphone), ou dans le navigateur tant que Supabase n'est pas configuré
- 💸 **0 €** : GitHub Actions + cron-job.org + Supabase gratuit

---

## Installation (≈ 20 minutes, une seule fois)

### Étape 1 — Créer ton bot Telegram

1. Installe Telegram sur ton téléphone et crée un compte (si ce n'est pas déjà fait).
2. Dans la recherche Telegram, tape **@BotFather** (badge bleu officiel) et ouvre la conversation.
3. Envoie `/newbot`, puis :
   - un nom, par ex. `Radar Stages`
   - un identifiant qui finit par `bot`, par ex. `radar_stages_adrien_bot`
4. BotFather te répond avec un **token** du genre `7123456789:AAH...`. Garde-le pour toi : c'est la clé de ton bot.
5. Clique sur le lien de ton bot (`t.me/radar_stages_adrien_bot`) et appuie sur **Démarrer**.
6. Dans le Terminal, va dans le dossier du projet et lance (remplace par ton token) :
   ```bash
   cd "$HOME/Desktop/Master in FI/Career Center/radar-stages"
   python3 -m radar telegram 7123456789:AAH...
   ```
   Tu reçois « ✅ Radar Stages est bien connecté » sur Telegram, et le Terminal affiche ton **TELEGRAM_CHAT_ID** (un nombre). Note-le.

### Étape 2 — Mettre le projet sur GitHub

1. Crée un compte gratuit sur **github.com**.
2. Installe **GitHub Desktop** (desktop.github.com) et connecte-toi avec ce compte.
3. Dans GitHub Desktop : *File → Add Local Repository…* → choisis le dossier `radar-stages`. GitHub Desktop dit que ce n'est pas encore un dépôt : clique sur **create a repository**, laisse les options par défaut, puis **Create Repository**.
4. Clique sur **Publish repository** → **décoche « Keep this code private »** (public = minutes illimitées + tableau de bord gratuit) → *Publish*.

### Étape 3 — Donner les clés Telegram à GitHub (en secret)

Sur github.com, dans ton dépôt `radar-stages` :
1. **Settings → Secrets and variables → Actions → New repository secret**
2. Nom `TELEGRAM_BOT_TOKEN` → valeur : ton token → *Add secret*
3. Nom `TELEGRAM_CHAT_ID` → valeur : ton chat id → *Add secret*

Les secrets ne sont jamais visibles publiquement, même si le dépôt est public.

### Étape 4 — Activer le tableau de bord

**Settings → Pages** → *Source* : « Deploy from a branch » → Branch : `main` / dossier `/docs` → *Save*.
Ton tableau de bord sera à l'adresse `https://TON-PSEUDO.github.io/radar-stages/` (le lien est aussi dans chaque message Telegram).

### Étape 5 — Lancer le radar

Onglet **Actions** → si GitHub le demande, clique *I understand my workflows, go ahead and enable them* → **Radar Stages** → **Run workflow**.

Après ~2 minutes tu reçois le message « 📡 Radar Stages activé ! » avec les meilleures offres déjà ouvertes. Ensuite, tout est automatique.

---

## Utilisation au quotidien

| Je veux… | Comment |
|---|---|
| Ajouter / retirer une boîte | Modifier `companies.csv`. `cible = 1` = grande boîte (onglet *Mes cibles*). `source = manuel` = pas lisible automatiquement → liste « À vérifier toi-même ». |
| Ajouter une spring à surveiller | Ajouter une ligne à `programmes.csv` |
| Mettre à jour mon profil (année de diplôme, césure, langues) | `config.json` → `profile` |
| Lancer un scan tout de suite | github.com → Actions → Radar Stages → Run workflow |
| Tester en local | `python3 -m radar test` (toutes les sources) ou `python3 -m radar test Lazard KKR` |

**Ciblée (A)** = stage/spring/off-cycle en M&A, IB, PE, dette privée, restructuring, ECM/DCM, infra, immobilier… ou tout stage « métier » chez une boutique / un fonds. **Autre (B)** = stage non ciblé (tech, risques, audit, sales & trading, events…) : visible dans *Toutes les offres*.

## Sources

- **Sites carrières des boîtes** (`companies.csv`) : Workday, Oracle, Greenhouse, Oleeo, SmartRecruiters…
- **Sources découvertes automatiquement** : le radar suit les liens « Apply » des pages étudiants (lues en silence) et de YourFinanceJob, et ajoute seul les plateformes cachées.
- **YourFinanceJob** et **eFinancialCareers** (plans du site publics, FR / UK / US / Suisse) : complètent ce que les sites des boîtes ne montrent pas.
- **TrackR** et **L3vlUp** pour l'onglet Springs.
- Non utilisés : Welcome to the Jungle, Hellowork (interdisent les robots), APEC, JobTeaser, LinkedIn (bloqués / connexion requise).

## Rythme des scans

- toutes les 15 min : cron-job.org déclenche le scan sur GitHub (GitHub seul ne tient pas ce rythme) ; un déclenchement de secours GitHub existe aussi
- à chaque scan : toutes les sources, découverte de sources
- toutes les heures : lecture intégrale des grands sites (JPMorgan, Citi…) + eFinancialCareers
- une offre qui disparaît est vérifiée en ouvrant son lien : « Fermée » dès qu'elle n'existe plus

## Supabase (Contacts + Mon suivi)

1. Projet gratuit sur supabase.com, puis SQL Editor → coller `supabase.sql` → Run.
2. Authentication → Users → *Add user* (ton e-mail + un mot de passe) ; Authentication → Sign In / Providers → désactiver *Allow new users to sign up*.
3. Project Settings → API : copier *Project URL* et la clé *anon public* dans `config.json` → `supabase`. (La clé anon est faite pour être publique : sans ton mot de passe, elle ne donne accès à rien.)
4. Le radar « réveille » la base une fois par jour (Supabase met en pause les projets gratuits inactifs 7 jours).

## Comment ça marche

`radar/sources.py` sait lire les plateformes de recrutement les plus utilisées en finance (Workday, Oracle, Greenhouse, Lever, Oleeo/tal.net, SmartRecruiters, Recruitee, Teamtailor, Ashby, Pinpoint, Workable, iCIMS, Talentsoft…) plus les API maison de Goldman Sachs et Deutsche Bank. Pour les boîtes sans plateforme, le mode `watch` surveille le texte de la page carrière.

Chaque scan compare avec `data/state.json` : une offre jamais vue = notification. Une offre absente 3 scans de suite = marquée « fermée ». Une source qui renvoie soudain moitié moins d'offres est ignorée pour ce scan (protection contre les pages mal chargées).

Si une boîte change de site, elle apparaît dans *Stats → Sources en panne* : il suffit de corriger sa ligne dans `companies.csv` (ou de demander à Claude).

**Limites connues** : BNP Paribas, Société Générale, Natixis, UBS et quelques autres bloquent la lecture automatique ou n'ont pas de plateforme lisible → elles sont dans la liste « À vérifier toi-même » de *Mes cibles*. Pour ces boîtes, crée des alertes e-mail sur leur site et sur JobTeaser.
