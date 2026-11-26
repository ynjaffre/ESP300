import unittest

from esp300_check import display_decimals, make_report, positive_number, read_parameters


class FakeDevice:
    def __init__(self, **overrides):
        self.commands = []
        self.responses = {
            "SN?": "2", "ZB?": "100H", "SU?": "0.001",
            "FR?": "0.01", "QS?": "10",
            "VA?": "1", "AC?": "2", "AG?": "2",
            "SL?": "-50", "SR?": "50",
        }
        self.responses.update(overrides)

    def query(self, command):
        self.commands.append(command)
        return self.responses[command[1:]]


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
            ["2SN?", "2ZB?", "2SU?", "2VA?", "2AC?", "2AG?", "2SL?", "2SR?"],
        )
        report = make_report(values, 1, 0.01)
        self.assertIn("COHERENCE NUMERIQUE DES PARAMETRES EXAMINES", report)
        self.assertIn("1 decimale(s)", report)
        self.assertIn("ni la precision", report)

    def test_exact_resolution_threshold_and_coarser_increment(self):
        for increment, expected in (("1", False), ("1.0001", True)):
            values = read_parameters(FakeDevice(**{"SU?": increment}), 1)
            report = make_report(values, 1, 0.01)
            self.assertEqual("INCOHERENCES DETECTEES" in report, expected)

    def test_unit_conversion(self):
        for unit, increment, coherent in (
            ("3", "100", True), ("3", "1001", False),
            ("4", "0.01", True), ("4", "0.1", False),
        ):
            with self.subTest(unit=unit, increment=increment):
                values = read_parameters(FakeDevice(**{
                    "SN?": unit, "SU?": increment, "SL?": "-1000000", "SR?": "1000000",
                }), 1)
                report = make_report(values, 1, 0.01)
                self.assertEqual("INCOHERENCES DETECTEES" not in report, coherent)

    def test_unknown_units_and_missing_mechanical_spec_are_not_passes(self):
        for unit in ("0", "1", "7", "99"):
            values = read_parameters(FakeDevice(**{"SN?": unit}), 1)
            report = make_report(values, 1)
            self.assertIn("VERIFICATION INCOMPLETE", report)
            self.assertIn("comparaison en mm impossible", report)
        report = make_report(read_parameters(FakeDevice(), 1), 1)
        self.assertIn("VERIFICATION INCOMPLETE", report)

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

    def test_invalid_read_stops_instead_of_shifting_responses(self):
        for response in ("", "garbage", "nan", "inf"):
            dev = FakeDevice(**{"SU?": response})
            with self.subTest(response=response), self.assertRaises(ValueError):
                read_parameters(dev, 1)
            self.assertEqual(dev.commands[-1], "1SU?")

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


if __name__ == "__main__":
    unittest.main()
