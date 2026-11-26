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

# SN is a unit label, not a calibration: the stage scale must be verified.
LINEAR_UNITS = {
    2: ("mm", 1.0),
    3: ("um", 0.001),
    4: ("inch", 25.4),
    5: ("milli-inch", 0.0254),
    6: ("micro-inch", 0.0000254),
}


def positive_number(text):
    value = float(text.replace(",", "."))
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Saisir une valeur strictement positive et finie.")
    return value


def display_decimals(resolution):
    """Keep the decimal display increment at most one tenth of the requirement."""
    increment = Decimal(str(resolution)) / 10
    return max(0, -increment.adjusted())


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

    read("SN?", int)
    flags = read("ZB?", lambda text: int(text.strip().upper().removesuffix("H"), 16))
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
    return values


def make_report(values, resolution_mm, minimum_motion_mm=None):
    lines = [
        "Diagnostic en lecture seule : aucun mouvement, aucun reglage modifie.",
        f"Resolution demandee : {resolution_mm:g} mm",
        f"Affichage conseille en mm : {display_decimals(resolution_mm)} decimale(s)",
        "(pas d'affichage <= resolution demandee / 10 ; pas une tolerance d'essai)",
        "",
        "Parametres lus (valeurs dans les unites configurees de l'axe) :",
    ]
    lines.extend(f"  {command} = {value}" for command, value in values.items())
    problems = []
    unknowns = []
    unit = LINEAR_UNITS.get(values["SN?"])
    if unit is None:
        unknowns.append(
            "SN? n'indique pas une unite lineaire prise en charge : comparaison "
            "en mm impossible sans conversion/calibration (comptes, pas ou angle)."
        )
    else:
        label, mm_per_unit = unit
        lines += ["", f"Unite declaree : {label}"]
        lines.append(
            "Affichage conseille dans cette unite : "
            f"{display_decimals(resolution_mm / mm_per_unit)} decimale(s)"
        )
        flags = values["ZB?"]
        if flags & 0x100:
            increment = values["SU?"]
            source = "SU? (increment codeur configure)"
        else:
            increment = values["FR?"]
            source = "FR? (pas moteur configure)"
            if flags & 0x200:
                microsteps = values["QS?"]
                if microsteps <= 0:
                    problems.append("QS? doit etre strictement positif.")
                    increment = None
                else:
                    increment /= microsteps
                    source = "FR? / QS? (increment de commande, pas une mesure)"
            unknowns.append(
                "Retour codeur desactive (bit 8 de ZB?) : une position commandee "
                "ne prouve pas la position mecanique reelle."
            )
        if increment is not None:
            increment_mm = increment * mm_per_unit
            lines.append(f"{source} : {increment_mm:g} mm")
            if increment_mm <= 0:
                problems.append("L'increment configure doit etre strictement positif.")
            elif increment_mm > resolution_mm:
                problems.append("L'increment configure depasse la resolution demandee.")
            else:
                lines.append(
                    f"Rapport resolution demandee / increment : "
                    f"{resolution_mm / increment_mm:g}"
                )
                lines.append("Increment configure suffisamment fin sur le plan numerique.")
        if values["SL?"] >= values["SR?"]:
            problems.append("Les limites logicielles ne sont pas ordonnees (SL? >= SR?).")
        if values["SR?"] - values["SL?"] < resolution_mm / mm_per_unit:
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

    if problems:
        verdict = "INCOHERENCES DETECTEES"
    elif unknowns:
        verdict = "VERIFICATION INCOMPLETE"
    else:
        verdict = "COHERENCE NUMERIQUE DES PARAMETRES EXAMINES"
    lines += ["", verdict]
    lines.extend(f"ATTENTION : {text}" for text in problems)
    lines.extend(f"NON VERIFIE : {text}" for text in unknowns)
    lines += [
        "",
        "SN? est une etiquette : sa correspondance avec l'echelle physique doit etre confirmee.",
        "Ce controle ne valide ni la calibration, ni la precision, ni la repetabilite,",
        "ni le reglage de l'asservissement ou son erreur de poursuite en mouvement.",
        "Pour cela : fiche platine/capteur et mesure independante sous charge sont necessaires.",
        "Ne pas modifier SU, FR, QS ou les gains pour reduire les decimales affichees.",
        "Le nombre de decimales ne change ni le codeur/resolver ni le paquet UDP float32.",
    ]
    return "\n".join(lines)


class CheckApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ESP300 - verification des parametres (lecture seule)")
        self.geometry("920x680")
        self.results = queue.Queue()
        self.busy = False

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
        self.resolution = tk.StringVar(value="1")
        self.minimum_motion = tk.StringVar()
        fields = [
            ("Port", self.port),
            ("Baud", self.baud),
            ("Resolution souhaitee (mm)", self.resolution),
            ("MIM constructeur (mm, facultatif)", self.minimum_motion),
        ]
        for row, (label, variable) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w")
            ttk.Entry(form, textvariable=variable).grid(row=row, column=1, sticky="ew")
        ttk.Label(form, text="Axe").grid(row=4, column=0, sticky="w")
        ttk.Combobox(
            form, textvariable=self.axis, values=self.axis_labels, state="readonly"
        ).grid(row=4, column=1, sticky="ew")
        self.button = ttk.Button(form, text="Verifier", command=self.start_check)
        self.button.grid(row=5, column=0, columnspan=2, pady=8)
        ttk.Label(
            self, text="Fermer/deconnecter l'interface de pilotage avant cette verification."
        ).pack(anchor="w", padx=8)
        self.status = tk.StringVar(value="Pret. Aucun mouvement ne sera demande.")
        ttk.Label(self, textvariable=self.status).pack(anchor="w", padx=8, pady=4)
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
            baud = int(self.baud.get())
            if baud <= 0 or not self.port.get().strip():
                raise ValueError("Verifier le port et le baudrate.")
        except ValueError as exc:
            messagebox.showerror("Parametres invalides", str(exc))
            return
        if self.busy:
            return
        axis = self.axis_labels.index(self.axis.get()) + 1
        self.busy = True
        self.button.configure(state="disabled")
        self.show_report("")
        self.status.set("Lecture des parametres en cours...")
        threading.Thread(
            target=self.check,
            args=(self.port.get().strip(), baud, axis, resolution, minimum_motion),
            daemon=True,
        ).start()

    def check(self, port, baud, axis, resolution, minimum_motion):
        try:
            dev = ESP300(port, baud)
            try:
                values = read_parameters(dev, axis)
            finally:
                dev.close()
            report = f"Axe {axis} - {port}, {baud} bauds\n\n"
            report += make_report(values, resolution, minimum_motion)
        except (serial.SerialException, OSError, ValueError) as exc:
            self.results.put((False, str(exc)))
        else:
            self.results.put((True, report))

    def receive_result(self):
        try:
            success, text = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.button.configure(state="normal")
            self.show_report(text)
            self.status.set(
                "Lecture terminee : consulter le rapport."
                if success else "Echec de lecture : aucun diagnostic valide."
            )
        self.after_id = self.after(100, self.receive_result)


if __name__ == "__main__":
    CheckApp().mainloop()
