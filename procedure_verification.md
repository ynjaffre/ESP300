# Vérification des paramètres de l'ESP300

Cette procédure effectue une vérification numérique en lecture seule, sans
déplacement, activation du moteur, écriture de paramètre, réinitialisation ni
effacement du tampon d'erreurs. Elle interroge uniquement l'axe sélectionné.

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
plus récent**, sans imposer une version exacte. PyMeasure n'est pas nécessaire.

## Préparation et lancement

1. Déconnecter ou fermer l'interface de pilotage avant la vérification.
2. Dans un terminal ouvert dans le dossier du projet, installer les dépendances
   avec `py -3.13 -m pip install -r requirements.txt` (ou `py -3.12 -m pip
   install -r requirements.txt` pour Python 3.12).
3. Lancer l'outil :

   ```sh
   py -3.13 esp300_check.py
   ```

   Avec Python 3.12, utiliser `py -3.12 esp300_check.py`.

4. Vérifier le port série et le débit : par défaut, **COM14 / 19200 bauds**.
5. Sélectionner l'axe ; les noms proviennent de `config.json`.
6. Saisir la résolution demandée en **mm** et, si elle est connue, la valeur
   constructeur du déplacement minimal incrémental (MIM), également en mm.
7. Cliquer sur **Verifier**, puis consulter le rapport.

## Lecture du rapport

L'outil lit l'unité déclarée (`SN?`) et la configuration du retour (`ZB?`).
Si le retour codeur est actif, il lit l'incrément codeur configuré (`SU?`).
Sinon, il lit le pas moteur (`FR?`) et, si applicable, le facteur de micropas
(`QS?`). Il lit aussi la vitesse (`VA?`), l'accélération et la décélération
(`AC?` et `AG?`), ainsi que les limites logicielles (`SL?` et `SR?`).

Le rapport signale notamment un incrément configuré ou un MIM supérieur à la
résolution demandée, des incréments invalides, des paramètres de mouvement
négatifs ou des limites logicielles incohérentes. Une réponse manquante ou
invalide interrompt la lecture : elle ne donne pas un résultat favorable.
Sans MIM renseigné, avec un retour codeur désactivé ou avec une vitesse,
accélération ou décélération nulle, la vérification reste incomplète.

Les unités linéaires prises en charge (mm, micromètres, pouces et sous-unités)
sont converties en mm. Les comptes, pas moteur, unités angulaires ou inconnues
ne peuvent pas être comparés en mm sans conversion ou calibration. **SN est
une étiquette**, pas une preuve que l'échelle configurée correspond à la
platine physique. L'interprétation de l'incrément moteur suit celle du pilote
EPICS ESP300 ; elle ne prouve pas la résolution mécanique.

Pour une résolution demandée de **1 mm**, le rapport conseille **une décimale
en mm** (pas d'affichage de 0,1 mm). C'est une convention de lisibilité, pas
une tolérance d'essai ni une modification automatique de l'interface de
pilotage : son affichage à quatre décimales et le format UDP float32 restent
inchangés. L'arrondi ne change ni le codeur ou resolver, ni l'échelle, ni la
résolution du contrôleur ou son asservissement. Ne pas modifier SU, FR, QS ou
les gains PID pour simplement réduire le nombre de décimales affichées.

**Ce contrôle ne constitue pas une acceptation métrologique.** La calibration,
la précision, la répétabilité, le jeu et l'erreur de poursuite sous charge
nécessitent les spécifications de la platine et du capteur ainsi que des
mesures indépendantes. L'outil n'identifie pas le modèle de resolver et ne
règle pas son électronique.

## Références techniques

- [PyMeasure ESP300](https://pymeasure.readthedocs.io/en/latest/api/instruments/newport/esp300.html) :
  documentation des commandes de base et des codes d'unité. PyMeasure n'est
  ni installé ni utilisé par le projet.
- [Pilote EPICS ESP300](https://github.com/epics-motor/motorNewport/blob/master/newportApp/src/drvESP300.cc) :
  bits de configuration du retour et interprétation de SU, FR et QS.
