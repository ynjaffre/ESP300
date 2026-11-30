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
        self.assertIn("VA? = 1.0 mm/s", report)
        self.assertIn("AC? = 2.0 mm/s2", report)
        self.assertIn("AG? = 2.0 mm/s2", report)
        self.assertIn("ne permet", report)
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
        self.assertIn("Autres bits non interpretes : 0x1", report)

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


    def test_zero_limits_do_not_assert_a_limit_failure_or_protection(self):
        values = read_parameters(FakeDevice(**{"SL?": "0", "SR?": "0"}), 1)
        report = make_report(values, 1, 0.01)
        self.assertIn("VERIFICATION INCOMPLETE", report)
        self.assertIn("protection par limites", report)
        self.assertNotIn("INCOHERENCES DETECTEES", report)


if __name__ == "__main__":
    unittest.main()
