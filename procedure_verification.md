# Vérification et correction contrôlée de l'ESP300

La vérification lit les paramètres sans déplacement ni modification. Une
séquence de correction facultative est ensuite proposée pour l'axe 2 ; aucune
commande de cette séquence n'est envoyée sans confirmation individuelle.

## Téléchargements et versions

Pour un PC Windows 64 bits, utiliser **Python 3.12 ou 3.13**, au maximum :

- [Python 3.13.17](https://www.python.org/downloads/release/python-31317/)
- [Python 3.12.10](https://www.python.org/downloads/release/python-31210/)

Sur la page choisie, sélectionner *Windows installer (64-bit)*. Pendant
l'installation, conserver les composants pip et Tcl/Tk nécessaires à l'interface.
Ces installateurs ne contiennent pas nécessairement les derniers correctifs de
sécurité : les versions plus récentes de ces branches sont publiées en code
source uniquement. Vérifier les mises à jour et les contraintes de sécurité
avant utilisation.

La dépendance série est [pySerial 3.5](https://pypi.org/project/pyserial/3.5/).
Elle s'installe avec la commande ci-dessous : inutile de télécharger un
installateur séparé. Le fichier `requirements.txt` demande pySerial **3.5 ou
plus récent**, sans imposer une version exacte.

## Environnement Python et proxy

Ouvrir une nouvelle **Invite de commandes (CMD)**, et non PowerShell ni un
terminal avec un environnement déjà activé. Se placer dans le dossier du projet
(avec `cd /d "chemin-du-projet"` si le lecteur change), puis créer
l'environnement local `.venv` :

```bat
py -3.12 -E -m venv .venv
```

Pour Python 3.13, remplacer `-3.12` par `-3.13`. L'option `-E` demande à Python
d'ignorer les variables d'environnement `PYTHONHOME` et `PYTHONPATH`, qui peuvent
faire chercher une autre installation. Le dossier `.venv` est propre à chaque
ordinateur : il n'est pas partagé dans Git et doit être créé sur le PC où
l'outil sera utilisé. Les commandes suivantes utilisent directement son
interpréteur, sans activation préalable.

Si `-E` ne suffit pas, utiliser `-I` à la place : `-I` est plus strict et
isole aussi le dossier courant et les variables utilisateur. Par exemple :

```bat
py -3.13 -I -m venv .venv
```

### Si `py -3.12` indique « Unable to create process »

Si le message désigne `C:\Program Files\Python312\python.exe` comme introuvable,
le lanceur `py` tente d'utiliser une installation absente ou déplacée. Passer
de PowerShell à CMD ne suffit pas à corriger ce chemin.

Dans le nouveau CMD, vérifier les installations disponibles :

```bat
py -0p
where python
```

Ne pas recréer `.venv` depuis le terminal où il est déjà activé. `where python`
peut afficher un ancien environnement ou un alias WindowsApps : ce n'est pas
une preuve qu'un Python 3.12 utilisable est installé.

Si un autre chemin vers Python existe, vérifier directement sa version, puis
l'utiliser pour créer l'environnement. Remplacer le chemin d'exemple par le
chemin réel et continuer uniquement si la version est bien 3.12 ou 3.13 :

```bat
"C:\chemin-reel\python.exe" --version
"C:\chemin-reel\python.exe" -E -m venv .venv
```

Si aucune installation utilisable n'est trouvée, installer ou réparer Python
avec l'installateur officiel indiqué plus haut, puis ouvrir un nouveau CMD.
Si `.venv` existe déjà, ne pas l'écraser : vérifier d'abord
`.venv\Scripts\python.exe --version`. S'il est inutilisable, le renommer pour le
conserver avant de créer le nouvel environnement.

### Proxy facultatif et installation

Si un proxy est nécessaire pour télécharger les dépendances, renseigner son
adresse et son port dans **ce même CMD**, avant l'installation :

```bat
set "HTTP_PROXY=http://adresse-du-proxy:port"
set "HTTPS_PROXY=http://adresse-du-proxy:port"
```

Remplacer l'adresse et le port par ceux fournis par le service informatique.
Ces variables ne valent que pour le terminal courant. Si le proxy demande une
authentification ou un certificat d'entreprise, demander la méthode autorisée
au service informatique ; ne pas enregistrer d'identifiants dans le dépôt ni
désactiver la vérification TLS.

Installer ensuite les dépendances :

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Lancement de la vérification

1. Déconnecter ou fermer l'interface de pilotage avant la vérification.
2. Dans CMD, depuis le dossier du projet, lancer :

   ```bat
   .venv\Scripts\python.exe esp300_check.py
   ```

3. Vérifier le port série et le débit : par défaut, **COM14 / 19200 bauds**.
4. Sélectionner l'axe ; les noms proviennent de `config.json`.
5. Saisir la résolution demandée en **mm** et, si elle est connue, la valeur
   constructeur du déplacement minimal incrémental (MIM), également en mm.
6. Cliquer sur **Verifier**, puis consulter le rapport. Le champ **SU souhaité**
   est facultatif et reste vide tant qu'aucune valeur n'a été choisie.

## Lecture du rapport

L'outil lit l'unité déclarée (`SN?`) et la configuration du retour (`ZB?`).
Si le retour codeur est actif, il lit l'incrément codeur configuré (`SU?`).
Sinon, il lit le pas moteur (`FR?`) et, si applicable, le facteur de micropas
(`QS?`). Il lit aussi la vitesse (`VA?`), l'accélération et la décélération
(`AC?` et `AG?`), la position instantanée lue (`TP`), les limites (`SL?` et
`SR?`) et leur configuration (`ZS?`). Les positions et limites sont en mm, la
vitesse en mm/s et l'accélération ainsi que la décélération en mm/s².

`TP` est une lecture de position courante, pas le pas moteur (`FR?`) ni une
mesure de résolution mécanique. L'interface principale affiche `TP` avec
deux décimales pour une lecture plus adaptée à l'objectif par défaut de
0,1 mm ; cet affichage ne règle pas la résolution du contrôleur.
Le ratio de résolution nomme également le paramètre utilisé (`SU?`, `FR?` ou
`FR? / QS?`) pour qu'il soit clair d'où vient l'incrément.

Le rapport décode les bits 0 à 2, 8 et 9 de `ZB?`, et les bits 0 à 2 de
`ZS?`. `ZS?` précise notamment si les limites `SL?`/`SR?` sont actives.
Par exemple `ZB? = 300H` correspond à 768 en décimal : les bits 8 et 9 sont
à 1 et le pilote utilise `SU?`. L'effet précis du bit 9 quand le bit 8 est
aussi à 1 n'a pas été confirmé.

Le rapport signale notamment un incrément configuré ou un MIM supérieur à la
résolution demandée, des incréments invalides, des paramètres de mouvement
négatifs ou des limites logicielles incohérentes. Une réponse manquante ou
invalide interrompt la lecture : elle ne donne pas un résultat favorable.
Sans MIM renseigné, avec un retour codeur désactivé ou avec une vitesse,
accélération ou décélération nulle, la vérification reste incomplète.
Les valeurs `SL?` et `SR?` sont interprétées selon le bit 0 de `ZS?` ; deux
limites à zéro ne sont pas déclarées incohérentes à elles seules.

Seuls les axes déclarés en mm (`SN? = 2`) sont acceptés : si l'unité est
différente ou illisible, la lecture est interrompue sans conversion ni
modification du contrôleur. **SN est une étiquette**, pas une preuve que
l'échelle configurée correspond à la platine physique : vérifier aussi la
calibration et l'échelle réelle. L'interprétation de l'incrément moteur suit
celle du pilote EPICS ESP300 ; elle ne prouve pas la résolution mécanique.

Pour une résolution demandée de **1 mm**, le rapport conseille **une décimale
en mm** (pas d'affichage de 0,1 mm). C'est une convention de lisibilité, pas
une tolérance d'essai ni une modification des paramètres du contrôleur.
L'interface principale arrondit la position affichée à deux décimales ; le
paquet UDP continue d'envoyer les valeurs lues en float32. L'arrondi ne change
ni le codeur ou resolver, ni l'échelle, ni la
résolution du contrôleur ou son asservissement. Ne pas modifier SU, FR, QS ou
les gains PID pour simplement réduire le nombre de décimales affichées.

**Ce contrôle ne constitue pas une acceptation métrologique.** La calibration,
la précision, la répétabilité, le jeu et l'erreur de poursuite sous charge
nécessitent les spécifications de la platine et du capteur ainsi que des
mesures indépendantes. L'outil n'identifie pas le modèle de resolver et ne
règle pas son électronique.

## Séquence facultative pour l'axe 2

Le champ **SU souhaité** est vide par défaut. Le diagnostic ne détermine pas
la valeur correcte pour l'axe 2 : la vérifier à partir de la documentation du
capteur et de la platine avant de saisir une valeur. Une valeur saisie ne
constitue pas une recommandation validée par le diagnostic. Si elle diffère de
`SU?` et si le bit 8 de `ZB?` active le retour codeur, la séquence facultative
est affichée ; aucun envoi n'a lieu sans confirmation individuelle.

Avant de l'appliquer, vérifier la documentation de la platine et prévoir une
mesure physique indépendante. `SU` change l'échelle codeur interprétée par le
contrôleur ; valider un petit déplacement mesuré avant tout grand déplacement.
Fermer l'interface de pilotage et s'assurer que l'axe est arrêté.

Le panneau de commande présente une suite fixe et non éditable :

1. `2SU` suivi de la valeur saisie, puis lecture de `SU?` pour vérifier la
   valeur écrite.
2. `2QD` pour mettre à jour le pilote programmable.
3. `SM` pour sauvegarder les réglages de façon persistante.

Cliquer sur **Exécuter la prochaine commande** puis confirmer chaque étape.
Après une erreur, la suite n'est pas envoyée automatiquement. `SM` est une
écriture persistante ; ne la confirmer qu'après avoir vérifié les réglages.

## Référence technique

- [Pilote EPICS ESP300](https://github.com/epics-motor/motorNewport/blob/master/newportApp/src/drvESP300.cc) :
  bits de configuration du retour et interprétation de SU, FR et QS.
