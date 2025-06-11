from frappe.tests.utils import FrappeTestCase
import frappe
from making_tax_digital.api.mtd.fraud_prevention.display_header_validator import DisplayHeaderValidator

class TestDisplayHeaderValidator(FrappeTestCase):
    SCREEN_KEYS = ["width", "height", "scaling-factor", "colour-depth"]
    WINDOW_KEYS = ["width", "height"]

    def test_validate_valid_screens_header_returns_success(self):
        raw_value = "width=1920&height=1080&scaling-factor=1.25&colour-depth=24"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        validator.validate()
        self.assertEqual(validator.get_data()["width"], "1920")
        self.assertEqual(validator.get_data()["height"], "1080")
        self.assertEqual(validator.get_data()["scaling-factor"], "1.25")
        self.assertEqual(validator.get_data()["colour-depth"], "24")

    def test_validate_valid_window_header_returns_success(self):
        raw_value = "width=1366&height=768"
        validator = DisplayHeaderValidator("Gov-Client-Window-Size", raw_value, self.WINDOW_KEYS)
        validator.validate()
        self.assertEqual(validator.get_data()["width"], "1366")
        self.assertEqual(validator.get_data()["height"], "768")

    def test_validate_missing_required_key_throws_validation_error(self):
        raw_value = "width=1920&scaling-factor=1.5&colour-depth=24"  # missing height
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("height is missing", str(context.exception))

    def test_validate_invalid_width_format_throws_validation_error(self):
        raw_value = "width=1920px&height=1080&scaling-factor=1&colour-depth=16"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("width in Gov-Client-Screens must be a positive whole number", str(context.exception))

    def test_validate_float_width_throws_validation_error(self):
        raw_value = "width=1920.25&height=1080&scaling-factor=1&colour-depth=16"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("width in Gov-Client-Screens must be a positive whole number", str(context.exception))

    def test_validate_float_height_throws_validation_error(self):
        raw_value = "width=1920&height=1080.33&scaling-factor=1&colour-depth=16"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("height in Gov-Client-Screens must be a positive whole number", str(context.exception))

    def test_validate_invalid_scaling_factor_format_throws_validation_error(self):
        raw_value = "width=1920&height=1080&scaling-factor=abc&colour-depth=24"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("scaling-factor in Gov-Client-Screens must be a decimal number", str(context.exception))

    def test_validate_invalid_colour_depth_format_throws_validation_error(self):
        raw_value = "width=1920&height=1080&scaling-factor=1.0&colour-depth=deep"
        validator = DisplayHeaderValidator("Gov-Client-Screens", raw_value, self.SCREEN_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("colour-depth in Gov-Client-Screens must be an integer", str(context.exception))

    def test_validate_invalid_pair_format_throws_validation_error(self):
        raw_value = "width=1920&invalidpair&height=1080"
        validator = DisplayHeaderValidator("Gov-Client-Window-Size", raw_value, self.WINDOW_KEYS)
        with self.assertRaises(frappe.ValidationError) as context:
            validator.validate()
        self.assertIn("invalid key-value format", str(context.exception))