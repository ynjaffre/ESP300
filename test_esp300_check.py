import unittest
import queue
from unittest.mock import Mock, patch

from esp300_check import (
    CheckApp,
    apply_configuration_step,
    configuration_commands,
    display_decimals,
    make_report,
    positive_number,
    read_parameters,
)


class FakeDevice:
    def __init__(self, **overrides):
        self.commands = []
        self.responses = {
            "SN?": "2", "TP": "0.001", "ZB?": "100H", "SU?": "0.001",
            "FR?": "0.01", "QS?": "10",
            "VA?": "1", "AC?": "2", "AG?": "2",
            "SL?": "-50", "SR?": "50", "ZS?": "1H", "MD?": "1",
        }
        self.responses.update(overrides)
        self.writes = []

    def query(self, command):
        self.commands.append(command)
        return self.responses[command[1:]]

    def write(self, command):
        self.writes.append(command)
        if "SU" in command:
            self.responses["SU?"] = command.split("SU", 1)[1]

    def require_mm(self, axis):
        if self.query(f"{axis}SN?") != "2":
            raise ValueError("mm required")


class ParameterCheckTests(unittest.TestCase):
    def test_display_recommendation(self):
        for resolution, decimals in ((1, 1), (0.01, 3), (0.25, 2), (100, 0)):
            with self.subTest(resolution=resolution):
                self.assertEqual(display_decimals(resolution), decimals)
                self.assertLessEqual(10 ** -decimals, resolution / 10)

    def test_invalid_requirements(self):
        self.assertEqual(positive_number("0,25"), 0.25)
        for value in ("0", "-1", "nan", "inf", "abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                positive_number(value)

    def test_read_only_commands_and_encoder_branch(self):
        dev = FakeDevice()
        values = read_parameters(dev, 2)
        self.assertEqual(
            dev.commands,
            ["2SN?", "2TP", "2ZB?", "2SU?", "2VA?", "2AC?", "2AG?", "2SL?", "2SR?", "2ZS?"],
        )
        report = make_report(values, 1, 0.01, suggested_su=0.0001)
        self.assertIn("COHERENCE NUMERIQUE DES PARAMETRES EXAMINES", report)
        self.assertIn("1 decimale(s)", report)
        self.assertIn("VA? = 1.0 mm/s", report)
        self.assertIn("AC? = 2.0 mm/s2", report)
        self.assertIn("AG? = 2.0 mm/s2", report)
        self.assertIn("Position lue par le controleur (TP) : 0.001 mm.", report)
        self.assertIn("Rapport resolution demandee / SU? : 1000", report)
        self.assertIn("FR? = 0.01 mm", make_report(
            read_parameters(FakeDevice(**{"ZB?": "0H", "FR?": "0.01"}), 3), 0.1
        ))
        self.assertIn("VALEUR SAISIE A VERIFIER", report)
        self.assertNotIn("Ne pas modifier SU, FR, QS", report)

    def test_exact_resolution_threshold_and_coarser_increment(self):
        for increment, expected in (("1", False), ("1.0001", True)):
            values = read_parameters(FakeDevice(**{"SU?": increment}), 1)
            report = make_report(values, 1, 0.01)
            self.assertEqual("INCOHERENCES DETECTEES" in report, expected)

    def test_non_mm_units_are_rejected_before_other_queries(self):
        for unit in ("0", "1", "3", "4", "5", "6", "7", "99", "", "invalid"):
            dev = FakeDevice(**{"SN?": unit})
            with self.subTest(unit=unit), self.assertRaises(ValueError):
                read_parameters(dev, 1)
            self.assertEqual(dev.commands, ["1SN?"])

    def test_missing_mechanical_spec_is_not_a_pass(self):
        report = make_report(read_parameters(FakeDevice(), 1), 1)
        self.assertIn("VERIFICATION INCOMPLETE", report)

    def test_feedback_flags_are_explained(self):
        for value, encoder, bit9 in (
            ("0H", "desactive", "0"),
            ("100H", "active", "0"),
            ("200H", "desactive", "1"),
            ("300H", "active", "1"),
        ):
            with self.subTest(value=value):
                report = make_report(read_parameters(FakeDevice(**{"ZB?": value}), 1), 1)
                self.assertIn(f"Bit 8 - retour codeur : {encoder}", report)
                self.assertIn(f"Bit 9 : {bit9}", report)
        report = make_report(read_parameters(FakeDevice(**{"ZB?": "300H"}), 1), 1)
        self.assertIn("interpretation non confirmee", report)
        report = make_report(read_parameters(FakeDevice(**{"ZB?": "301H"}), 1), 1)
        self.assertIn("Bit 0 - detection d'erreur de retour : active", report)

    def test_stepper_branch_never_certifies_measured_resolution(self):
        for flags, query_microsteps in (("0H", False), ("200H", True)):
            dev = FakeDevice(**{"ZB?": flags})
            values = read_parameters(dev, 1)
            self.assertNotIn("1SU?", dev.commands)
            self.assertIn("1FR?", dev.commands)
            self.assertEqual("1QS?" in dev.commands, query_microsteps)
            report = make_report(values, 1, 0.01)
            self.assertIn("VERIFICATION INCOMPLETE", report)
            self.assertIn("Retour codeur desactive", report)
            self.assertIn(
                "Rapport resolution demandee / FR? / QS?"
                if query_microsteps else "Rapport resolution demandee / FR?",
                report,
            )

    def test_invalid_read_stops_instead_of_shifting_responses(self):
        for response in ("", "garbage", "nan", "inf"):
            dev = FakeDevice(**{"SU?": response})
            with self.subTest(response=response), self.assertRaises(ValueError):
                read_parameters(dev, 1)
            self.assertEqual(dev.commands[-1], "1SU?")
        for command in ("ZB?", "ZS?"):
            dev = FakeDevice(**{command: "-100H"})
            with self.subTest(command=command), self.assertRaises(ValueError):
                read_parameters(dev, 1)
            self.assertEqual(dev.commands[-1], f"1{command}")

    def test_invalid_settings_and_mechanical_resolution(self):
        for overrides in (
            {"SU?": "0"}, {"SU?": "-1"}, {"VA?": "-1"},
            {"SL?": "5", "SR?": "4"},
            {"SL?": "0", "SR?": "0.5"},
            {"ZB?": "200H", "QS?": "0"},
        ):
            with self.subTest(overrides=overrides):
                report = make_report(read_parameters(FakeDevice(**overrides), 1), 1, 0.01)
                self.assertIn("INCOHERENCES DETECTEES", report)
        report = make_report(read_parameters(FakeDevice(), 1), 1, 2)
        self.assertIn("Le MIM constructeur depasse", report)

    def test_zero_motion_profile_is_inconclusive(self):
        report = make_report(read_parameters(FakeDevice(**{"VA?": "0"}), 1), 1, 0.01)
        self.assertIn("VERIFICATION INCOMPLETE", report)
        self.assertIn("VA? est nul", report)


    def test_zero_limits_do_not_assert_a_limit_failure_or_protection(self):
        values = read_parameters(FakeDevice(**{"SL?": "0", "SR?": "0"}), 1)
        report = make_report(values, 1, 0.01)
        self.assertIn("VERIFICATION INCOMPLETE", report)
        self.assertIn("limites actives", report)
        self.assertNotIn("INCOHERENCES DETECTEES", report)

    def test_limit_range_is_checked_only_when_enabled_in_zs(self):
        values = read_parameters(
            FakeDevice(**{"SL?": "5", "SR?": "4", "ZS?": "0H"}), 1
        )
        report = make_report(values, 1, 0.01)
        self.assertIn("ne sont pas appliquees", report)
        self.assertNotIn("Les limites logicielles ne sont pas ordonnees", report)

        values = read_parameters(
            FakeDevice(**{"SL?": "5", "SR?": "4", "ZS?": "1H"}), 1
        )
        report = make_report(values, 1, 0.01)
        self.assertIn("Les limites logicielles ne sont pas ordonnees", report)

    def test_su_is_not_recommended_without_user_input(self):
        values = read_parameters(FakeDevice(**{"SU?": "0.1"}), 2)
        report = make_report(values, 0.1)
        self.assertIn("valeur SU adaptee a cet axe n'est pas determinee", report)
        self.assertNotIn("2SU", report)
        self.assertNotIn("valeur rapportee comme fonctionnelle", report)

    def test_su_input_is_not_presented_as_a_verified_recommendation(self):
        values = read_parameters(FakeDevice(**{"SU?": "0.1"}), 2)
        report = make_report(values, 0.1, suggested_su=0.02)
        self.assertIn("SU?=0.1 mm", report)
        self.assertIn("SU souhaite=0.02 mm", report)
        self.assertIn("valeur saisie n'est pas validee", report)
        self.assertIn("2SU0.02 ; 2QD ; SM", report)
        self.assertNotIn("valeur rapportee comme fonctionnelle", report)

    def test_empty_su_does_not_prepare_commands(self):
        app = Mock()
        app.results = queue.Queue()
        values = read_parameters(FakeDevice(**{"SU?": "0.1"}), 2)
        app.results.put(("check", True, "rapport", values, ("COM14", 19200, 2, None)))
        CheckApp.receive_result(app)
        app.show_commands.assert_not_called()
        app.apply_button.configure.assert_not_called()
        self.assertNotIn("current_setup", app.__dict__)

    def test_check_accepts_empty_su(self):
        app = Mock()
        app.resolution.get.return_value = "0.1"
        app.minimum_motion.get.return_value = ""
        app.suggested_su.get.return_value = ""
        app.baud.get.return_value = "19200"
        app.port.get.return_value = "COM14"
        app.axis.get.return_value = "2"
        app.axis_labels = ["1", "2", "3"]
        app.busy = False
        app.busy_step = False
        app.pending_commands = []
        with patch("esp300_check.threading.Thread") as thread:
            CheckApp.start_check(app)
        self.assertEqual(thread.call_args.kwargs["args"], ("COM14", 19200, 2, 0.1, None, None))
        thread.return_value.start.assert_called_once()

    def test_explicit_su_prepares_sequence(self):
        app = Mock()
        app.results = queue.Queue()
        values = read_parameters(FakeDevice(**{"SU?": "0.1"}), 2)
        app.results.put(("check", True, "rapport", values, ("COM14", 19200, 2, 0.02)))
        CheckApp.receive_result(app)
        self.assertEqual(app.pending_commands, [
            ("SU", "2SU0.02"), ("QD", "2QD"), ("SM", "SM"),
        ])
        app.apply_button.configure.assert_called_with(state="normal")

    def test_configuration_sequence_is_fixed_and_validated(self):
        self.assertEqual(
            configuration_commands(2, "0.0001"),
            ["2SU0.0001", "2QD", "SM"],
        )
        for axis in (0, 4):
            with self.subTest(axis=axis), self.assertRaises(ValueError):
                configuration_commands(axis, 0.0001)

    def test_configuration_step_requires_stationary_mm_axis_and_encoder(self):
        dev = FakeDevice()
        apply_configuration_step(dev, 2, "SU", 0.0001)
        self.assertEqual(dev.writes, ["2SU0.0001"])
        self.assertEqual(dev.responses["SU?"], "0.0001")

        for overrides, step, expected in (
            ({"MD?": "0"}, "SU", "Arreter"),
            ({"ZB?": "0H"}, "SU", "retour codeur"),
            ({"ZB?": "-100H"}, "SU", "negative"),
            ({"SN?": "1"}, "QD", "mm required"),
        ):
            dev = FakeDevice(**overrides)
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, expected):
                apply_configuration_step(dev, 2, step, 0.0001)
            self.assertEqual(dev.writes, [])

    def test_qd_requires_the_proposed_su_value(self):
        dev = FakeDevice(**{"SU?": "0.1"})
        with self.assertRaisesRegex(ValueError, "QD annule"):
            apply_configuration_step(dev, 2, "QD", 0.0001)
        self.assertEqual(dev.writes, [])

        dev = FakeDevice(**{"SU?": "0.0001"})
        apply_configuration_step(dev, 2, "QD", 0.0001)
        self.assertEqual(dev.writes, ["2QD"])

    def test_only_documented_configuration_steps_are_allowed(self):
        with self.assertRaisesRegex(ValueError, "non autorisee"):
            apply_configuration_step(FakeDevice(), 2, "2PA100", 0.0001)


if __name__ == "__main__":
    unittest.main()
