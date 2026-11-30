"""Read-only ESP300 parameter check, independent of the motion GUI."""
import math
import queue
import threading
import tkinter as tk
from decimal import Decimal
from tkinter import messagebox, ttk

import serial

from esp300 import BAUDRATE, ESP300, PORT
from esp300_gui import load_config

def positive_number(text):
    value = float(text.replace(",", "."))
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Saisir une valeur strictement positive et finie.")
    return value


def display_decimals(resolution):
    """Keep the decimal display increment at most one tenth of the requirement."""
    increment = Decimal(str(resolution)) / 10
    return max(0, -increment.adjusted())


def parse_hex_response(text):
    value = int(text.strip().upper().removesuffix("H"), 16)
    if value < 0:
        raise ValueError("Valeur de bits negative invalide.")
    return value


def configuration_commands(axis, su_value):
    if axis not in (1, 2, 3):
        raise ValueError("Axe invalide.")
    value = positive_number(str(su_value))
    return [f"{axis}SU{value:.12g}", f"{axis}QD", "SM"]


def apply_configuration_step(dev, axis, step, su_value):
    if step not in ("SU", "QD", "SM"):
        raise ValueError("Commande de configuration non autorisee.")
    dev.require_mm(axis)
    moving = dev.query(f"{axis}MD?")
    if moving not in ("0", "1"):
        raise ValueError(f"{axis}MD? : reponse invalide {moving!r}.")
    if moving == "0":
        raise ValueError("Arreter l'axe avant de modifier sa configuration.")

    if step == "SU":
        flags = parse_hex_response(dev.query(f"{axis}ZB?"))
        if not flags & 0x100:
            raise ValueError("SU s'applique seulement si le retour codeur est actif (bit 8 de ZB?).")
        value = positive_number(str(su_value))
        dev.write(f"{axis}SU{value:.12g}")
        actual = float(dev.query(f"{axis}SU?"))
        if not math.isclose(actual, value, rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError(f"SU? renvoie {actual:g}, valeur demandee {value:g}.")
    elif step == "QD":
        current_su = float(dev.query(f"{axis}SU?"))
        expected_su = positive_number(str(su_value))
        if not math.isclose(
            current_su, expected_su, rel_tol=1e-9, abs_tol=1e-12
        ):
            raise ValueError(
                f"SU?={current_su:g}; QD annule car la valeur cible n'est pas configuree."
            )
        dev.write(f"{axis}QD")
    else:
        dev.write("SM")


def read_parameters(dev, axis):
    """Query only documented read commands; stop at any untrustworthy response."""
    values = {}

    def read(command, parser):
        response = dev.query(f"{axis}{command}")
        if not response:
            raise ValueError(f"{axis}{command} : aucune reponse. Lecture interrompue.")
        try:
            value = parser(response)
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("Valeur non finie")
        except ValueError as exc:
            raise ValueError(
                f"{axis}{command} : reponse invalide {response!r}. Lecture interrompue."
            ) from exc
        values[command] = value
        return value

    if read("SN?", int) != 2:
        raise ValueError(f"{axis}SN? : l'axe doit etre configure en mm.")
    read("TP", float)
    flags = read("ZB?", parse_hex_response)
    if flags < 0:
        raise ValueError("ZB? : configuration negative invalide.")
    if flags & 0x100:
        read("SU?", float)
    else:
        read("FR?", float)
        if flags & 0x200:
            read("QS?", int)
    read("VA?", float)
    read("AC?", float)
    read("AG?", float)
    read("SL?", float)
    read("SR?", float)
    read("ZS?", parse_hex_response)
    return values


def make_report(values, resolution_mm, minimum_motion_mm=None, suggested_su=None):
    if values["SN?"] != 2:
        raise ValueError("SN? : l'axe doit etre configure en mm.")
    lines = [
        "Diagnostic en lecture seule : aucun mouvement, aucun reglage modifie.",
        f"Resolution demandee : {resolution_mm:g} mm",
        f"Affichage conseille en mm : {display_decimals(resolution_mm)} decimale(s)",
        "(pas d'affichage <= resolution demandee / 10 ; pas une tolerance d'essai)",
        "",
        "Parametres lus (positions en mm, vitesse en mm/s, acceleration en mm/s2) :",
    ]
    units = {"TP": " mm", "VA?": " mm/s", "AC?": " mm/s2", "AG?": " mm/s2",
             "SL?": " mm", "SR?": " mm", "SU?": " mm", "FR?": " mm"}
    lines.extend(f"  {command} = {value}{units.get(command, '')}" for command, value in values.items())
    problems = []
    unknowns = []
    flags = values["ZB?"]
    lines += [
        "", "Unite declaree : mm",
        f"Position lue par le controleur (TP) : {values['TP']:g} mm.",
        "Cette valeur instantanee n'est pas le pas configure ni une resolution mesuree.",
        "L'interface principale affiche TP avec 4 decimales ; le format ne prouve pas la precision.",
        f"ZB? : 0x{flags:X} ({flags} decimal)",
        f"  Bit 8 - retour codeur : {'active' if flags & 0x100 else 'desactive'}",
        f"  Bit 9 : {'1' if flags & 0x200 else '0'}",
        f"  Bit 0 - detection d'erreur de retour : {'active' if flags & 1 else 'desactive'}",
        f"  Bit 1 - couper le moteur sur erreur : {'active' if flags & 2 else 'desactive'}",
        f"  Bit 2 - arreter le mouvement sur erreur : {'active' if flags & 4 else 'desactive'}",
    ]
    if not flags & 0x100:
        lines.append(
            "  Positionnement pas-a-pas en boucle fermee : "
            f"{'active' if flags & 0x200 else 'desactive'}"
        )
    elif flags & 0x200:
        lines.append("  Bit 9 avec retour codeur actif : interpretation non confirmee.")
    if flags & ~0x307:
        lines.append(f"  Autres bits : 0x{flags & ~0x307:X} (non decrits ici)")
    zslimits = values["ZS?"]
    lines += [
        f"ZS? : 0x{zslimits:X} ({zslimits} decimal)",
        f"  Bit 0 - activation des limites logicielles : {'active' if zslimits & 1 else 'desactive'}",
        f"  Bit 1 - couper le moteur sur limite : {'active' if zslimits & 2 else 'desactive'}",
        f"  Bit 2 - arreter le mouvement sur limite : {'active' if zslimits & 4 else 'desactive'}",
    ]
    if flags & 0x100:
        increment = values["SU?"]
        source = "SU? (increment codeur configure)"
        ratio_variable = "SU?"
    else:
        increment = values["FR?"]
        source = "FR? (pas moteur configure)"
        ratio_variable = "FR?"
        if flags & 0x200:
            microsteps = values["QS?"]
            if microsteps <= 0:
                problems.append("QS? doit etre strictement positif.")
                increment = None
            else:
                increment /= microsteps
                source = "FR? / QS? (increment de commande, pas une mesure)"
                ratio_variable = "FR? / QS?"
        unknowns.append(
            "Retour codeur desactive (bit 8 de ZB?) : une position commandee "
            "ne prouve pas la position mecanique reelle."
        )
    if increment is not None:
        lines.append(f"{source} : {increment:g} mm")
        if increment <= 0:
            problems.append("L'increment configure doit etre strictement positif.")
        elif increment > resolution_mm:
            problems.append("L'increment configure depasse la resolution demandee.")
        else:
            lines.append(
                f"Rapport resolution demandee / {ratio_variable} : "
                f"{resolution_mm / increment:g}"
            )
            lines.append("Increment configure suffisamment fin sur le plan numerique.")
    if not zslimits & 1:
        unknowns.append("Bit 0 de ZS? desactive : les limites logicielles ne sont pas appliquees.")
    elif values["SL?"] == 0 and values["SR?"] == 0:
        unknowns.append("SL? et SR? sont a zero avec les limites actives : verifier avant mouvement.")
    elif values["SL?"] >= values["SR?"]:
        problems.append("Les limites logicielles ne sont pas ordonnees (SL? >= SR?).")
    elif values["SR?"] - values["SL?"] < resolution_mm:
        problems.append("La plage entre limites logicielles est inferieure a la resolution.")

    for command in ("VA?", "AC?", "AG?"):
        if values[command] < 0:
            problems.append(f"{command} est negatif : verifier le profil de mouvement.")
        elif values[command] == 0:
            unknowns.append(f"{command} est nul : conditions d'un essai en mouvement non verifiees.")

    if minimum_motion_mm is None:
        unknowns.append(
            "Deplacement minimal incremental (MIM) constructeur non renseigne : "
            "la finesse mecanique n'est pas verifiee."
        )
    else:
        lines.append(f"MIM constructeur renseigne : {minimum_motion_mm:g} mm")
        if minimum_motion_mm > resolution_mm:
            problems.append("Le MIM constructeur depasse la resolution demandee.")

    if suggested_su is not None and flags & 0x100:
        current_su = values["SU?"]
        if not math.isclose(current_su, suggested_su, rel_tol=1e-9, abs_tol=1e-12):
            lines += [
                "",
                f"VALEUR SAISIE A VERIFIER : SU?={current_su:g} mm ; "
                f"SU souhaite={suggested_su:g} mm.",
                "La valeur saisie n'est pas validee par ce diagnostic.",
                "SU change l'echelle codeur interpretee par le controleur : valider d'abord "
                "un petit deplacement mesure.",
                "Suite possible : " + " ; ".join(configuration_commands(2, suggested_su)),
            ]
    elif flags & 0x100:
        lines += [
            "",
            "La valeur SU adaptee a cet axe n'est pas determinee par ce diagnostic.",
            "Verifier l'echelle du capteur et la configuration de la platine avant modification.",
        ]

    if problems:
        verdict = "INCOHERENCES DETECTEES"
    elif unknowns:
        verdict = "VERIFICATION INCOMPLETE"
    else:
        verdict = "COHERENCE NUMERIQUE DES PARAMETRES EXAMINES"
    lines += ["", verdict]
    lines.extend(f"ATTENTION : {text}" for text in problems)
    lines.extend(f"NON VERIFIE : {text}" for text in unknowns)
    return "\n".join(lines)


class CheckApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ESP300 - verification et reglages confirmes")
        self.geometry("920x680")
        self.results = queue.Queue()
        self.busy = False
        self.busy_step = False
        self.pending_commands = []

        form = ttk.Frame(self, padding=8)
        form.pack(fill="x")
        self.port = tk.StringVar(value=PORT)
        self.baud = tk.StringVar(value=str(BAUDRATE))
        names = load_config()["axis_names"]
        self.axis_labels = [
            f"{axis} - {names[axis - 1] if axis <= len(names) else 'Axe'}"
            for axis in range(1, 4)
        ]
        self.axis = tk.StringVar(value=self.axis_labels[0])
        self.resolution = tk.StringVar(value="0.1")
        self.minimum_motion = tk.StringVar()
        self.suggested_su = tk.StringVar()
        fields = [
            ("Port", self.port),
            ("Baud", self.baud),
            ("Resolution souhaitee (mm)", self.resolution),
            ("MIM constructeur (mm, facultatif)", self.minimum_motion),
            ("SU souhaite (mm, axe 2, facultatif)", self.suggested_su),
        ]
        for row, (label, variable) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(form, textvariable=variable).grid(row=row, column=1, sticky="ew")
        ttk.Label(form, text="Axe").grid(row=5, column=0, sticky="w")
        ttk.Combobox(
            form, textvariable=self.axis, values=self.axis_labels, state="readonly"
        ).grid(row=5, column=1, sticky="ew")
        self.button = ttk.Button(form, text="Verifier", command=self.start_check)
        self.button.grid(row=6, column=0, columnspan=2, pady=8)
        ttk.Label(
            self, text="Fermer/deconnecter l'interface de pilotage avant cette verification."
        ).pack(anchor="w", padx=8)
        self.status = tk.StringVar(value="Pret. Aucun mouvement ne sera demande.")
        ttk.Label(self, textvariable=self.status).pack(anchor="w", padx=8, pady=4)
        command_frame = ttk.LabelFrame(self, text="Commandes de correction (une a la fois)")
        command_frame.pack(fill="x", padx=8, pady=4)
        self.commands = tk.Text(command_frame, height=3, state="disabled")
        self.commands.pack(fill="x", padx=4, pady=4)
        ttk.Label(
            command_frame,
            text="Ordre documente : SU, QD puis SM. Chaque commande demande confirmation.",
        ).pack(anchor="w", padx=4)
        self.apply_button = ttk.Button(
            command_frame, text="Executer la prochaine commande", command=self.apply_next
        )
        self.apply_button.pack(anchor="e", padx=4, pady=4)
        self.apply_button.configure(state="disabled")
        output = ttk.Frame(self)
        output.pack(fill="both", expand=True, padx=8, pady=8)
        self.report = tk.Text(output, wrap="word", state="disabled")
        scrollbar = ttk.Scrollbar(output, command=self.report.yview)
        self.report.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.report.pack(fill="both", expand=True)
        self.after_id = self.after(100, self.receive_result)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def destroy(self):
        self.after_cancel(self.after_id)
        super().destroy()

    def show_report(self, text):
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("1.0", text)
        self.report.configure(state="disabled")

    def start_check(self):
        try:
            resolution = positive_number(self.resolution.get())
            minimum_motion = (
                positive_number(self.minimum_motion.get())
                if self.minimum_motion.get().strip() else None
            )
            suggested_su = (
                positive_number(self.suggested_su.get())
                if self.suggested_su.get().strip() else None
            )
            baud = int(self.baud.get())
            if baud <= 0 or not self.port.get().strip():
                raise ValueError("Verifier le port et le baudrate.")
        except ValueError as exc:
            messagebox.showerror("Parametres invalides", str(exc))
            return
        if self.busy or self.busy_step or self.pending_commands:
            return
        axis = self.axis_labels.index(self.axis.get()) + 1
        self.pending_commands = []
        self.apply_button.configure(state="disabled")
        self.show_commands("")
        self.busy = True
        self.button.configure(state="disabled")
        self.show_report("")
        self.status.set("Lecture des parametres en cours...")
        threading.Thread(
            target=self.check,
            args=(self.port.get().strip(), baud, axis, resolution, minimum_motion, suggested_su),
            daemon=True,
        ).start()

    def check(self, port, baud, axis, resolution, minimum_motion, suggested_su):
        try:
            dev = ESP300(port, baud)
            try:
                values = read_parameters(dev, axis)
            finally:
                dev.close()
            report = f"Axe {axis} - {port}, {baud} bauds\n\n"
            report += make_report(
                values, resolution, minimum_motion,
                suggested_su if axis == 2 else None,
            )
        except (serial.SerialException, OSError, ValueError) as exc:
            self.results.put(("check", False, str(exc), None, None))
        else:
            setup = (port, baud, axis, suggested_su)
            self.results.put(("check", True, report, values, setup))

    def show_commands(self, text):
        self.commands.configure(state="normal")
        self.commands.delete("1.0", "end")
        self.commands.insert("1.0", text)
        self.commands.configure(state="disabled")

    def apply_next(self):
        if self.busy or self.busy_step or not self.pending_commands:
            return
        step_name, command = self.pending_commands[0]
        descriptions = {
            "SU": "Modifier l'echelle codeur SU.",
            "QD": "Mettre a jour le pilote programmable (QD).",
            "SM": "Sauvegarder les reglages de facon persistante (SM).",
        }
        if not messagebox.askyesno(
            "Confirmer la commande",
            f"{descriptions[step_name]}\n\nCommande : {command}\n\nContinuer ?",
        ):
            return
        port, baud, axis, su_value = self.current_setup
        self.busy_step = True
        self.button.configure(state="disabled")
        self.apply_button.configure(state="disabled")
        self.status.set(f"Execution de {command}...")
        threading.Thread(
            target=self.apply_step,
            args=(port, baud, axis, step_name, su_value),
            daemon=True,
        ).start()

    def apply_step(self, port, baud, axis, step_name, su_value):
        try:
            dev = ESP300(port, baud)
            try:
                apply_configuration_step(dev, axis, step_name, su_value)
            finally:
                dev.close()
        except (serial.SerialException, OSError, ValueError) as exc:
            self.results.put(("step", False, str(exc), None, None))
        else:
            self.results.put(("step", True, step_name, None, None))

    def receive_result(self):
        try:
            kind, success, text, values, setup = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            if kind == "check":
                self.busy = False
                self.button.configure(state="normal")
                self.show_report(text)
                self.status.set(
                    "Lecture terminee : consulter le rapport."
                    if success else "Echec de lecture : aucun diagnostic valide."
                )
                if success:
                    port, baud, axis, su_value = setup
                    if (
                        axis == 2 and su_value is not None and values["ZB?"] & 0x100
                        and not math.isclose(values["SU?"], su_value, rel_tol=1e-9, abs_tol=1e-12)
                    ):
                        self.current_setup = setup
                        self.pending_commands = list(zip(
                            ("SU", "QD", "SM"),
                            configuration_commands(axis, su_value),
                        ))
                        self.show_commands("\n".join(command for _, command in self.pending_commands))
                        self.apply_button.configure(state="normal")
                        self.button.configure(state="disabled")
            else:
                self.busy_step = False
                if success:
                    step_name, _ = self.pending_commands.pop(0)
                    if step_name == "SM":
                        self.status.set("Sequence terminee : reglages sauvegardes.")
                        self.apply_button.configure(state="disabled")
                        self.button.configure(state="normal")
                    else:
                        self.status.set(
                            f"{step_name} envoyee; pas d'accuse de reception pour cette commande. "
                            "Verifier puis continuer."
                        )
                        self.apply_button.configure(state="normal")
                else:
                    self.status.set(f"Echec : {text} La commande reste disponible pour reprise.")
                    self.apply_button.configure(state="normal")
        self.after_id = self.after(100, self.receive_result)


if __name__ == "__main__":
    CheckApp().mainloop()
