from copy import deepcopy
import json
from typing import get_args

from frappe import ValidationError
from frappe.tests.utils import FrappeTestCase, patch

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import (
    BoxKey,
    BoxKeyEnum,
    get_box_metadata,
    init_box_settings,
    _update_filter,
    update_filter_without_company_date_box_keys,
    get_box_setting,
    render_settings_with_template,
    clone_box_settings,
    ensure_all_box_settings_exist,
    ensure_filter_exists_for_each_mandatory_box,
    get_box_label,
    get_box_label_with_box_number,
    is_calculated_box
)


class TestBoxSettings(FrappeTestCase):

    def test_box_key_enum_and_literal_should_have_same_keys(self):
        enum_keys = {e.value for e in BoxKeyEnum}
        literal_keys = set(get_args(BoxKey))

        self.assertSetEqual(enum_keys, literal_keys,
                            msg="BoxKeyEnum and BoxKey literal values must match")

    def test_get_box_metadata_when_called_should_include_all_box_keys(self):
        metadata = get_box_metadata()
        expected_keys = {e.value for e in BoxKeyEnum}
        self.assertTrue(set(metadata.keys()) == expected_keys)

    def test_init_box_settings_when_called_should_include_all_box_keys(self):
        settings = init_box_settings()
        expected_keys = {e.value for e in BoxKeyEnum}
        self.assertTrue(set(settings.keys()) == expected_keys)

    def test_get_box_metadata_when_called_should_return_valid_box_setting_format(self):
        metadata = get_box_metadata()
        for key, value in metadata.items():
            self.assertTrue(isinstance(value["box"], str))
            self.assertTrue(isinstance(value["label"], str))
            self.assertTrue(isinstance(value["description"], str))
            self.assertTrue(value["type"] in ("FETCH", "CALCULATE"))
            if value["type"] == "FETCH":
                self.assertIsNone(value["calculation_description"])
            if value["type"] == "CALCULATE":
                self.assertTrue(isinstance(
                    value["calculation_description"], str))
            if value["type"] == "FETCH":
                self.assertTrue(value["amount_calculation_direction"] in (
                    "CREDIT_MINUS_DEBIT", "DEBIT_MINUS_CREDIT"))
            else:
                self.assertNotIn("amount_calculation_direction", value.keys())

    def test_init_box_settings_when_called_should_return_valid_box_setting_format(self):
        metadata = get_box_metadata()
        settings = init_box_settings()
        for key, value in settings.items():
            if metadata[key]["type"] == "FETCH":
                self.assertEqual(value["filter"], {})
            else:
                self.assertIsNone(value["filter"])

    def test_get_box_metadata_when_modified_should_not_affect_other_instances(self):
        metadata1 = get_box_metadata()
        metadata2 = get_box_metadata()
        changed_label = "Changed Label"
        metadata1[BoxKeyEnum.VAT_DUE_SALES.value]["label"] = changed_label
        self.assertTrue(
            metadata2[BoxKeyEnum.VAT_DUE_SALES.value]["label"] != changed_label)
        self.assertEqual(
            metadata2[BoxKeyEnum.VAT_DUE_SALES.value]["label"], "VAT Due Sales")

    def test_update_filter_when_valid_input_should_update_filter_after_cleaning(self):
        settings = init_box_settings()
        updated = _update_filter(
            settings=settings,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            new_filter={
                "account_type": "Tax",
                "account": [],          # should not present in filter as value is empty list
                "voucher_type": "",     # should not present in filter as value is empty string
                "taxes_and_charges": None # should not present in filter as value is None
            },
        )

        cleaned_filter = updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"]
        self.assertTrue("account_type" in cleaned_filter)
        self.assertTrue("account" not in cleaned_filter)
        self.assertTrue("voucher_type" not in cleaned_filter)
        self.assertTrue("taxes_and_charges" not in cleaned_filter)

    def test_update_filter_when_exclude_keys_given_should_exclude_them(self):
        settings = init_box_settings()
        updated = _update_filter(
            settings=settings,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            new_filter={"a": 1, "b": 2, "account": "Test", "account_type": "Tax"},
            exclude_filter_keys=["b", "account"]
        )
        cleaned_filter = updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"]
        self.assertTrue("a" not in cleaned_filter)  # "a" is not in white listed keys, so should be removed
        self.assertTrue("b" not in cleaned_filter)  # "b" is in exclude keys, as well as not white listed,so should be removed
        self.assertTrue("account" not in cleaned_filter) # "account" is valid white listed key but is in exclude keys, so should be removed
        self.assertTrue("account_type" in cleaned_filter) # "account_type" is white listed key as well as not in exclude keys, so should be kept

    def test_update_filter_when_invalid_key_should_raise_key_error(self):
        settings = init_box_settings()
        with self.assertRaises(KeyError):
            _update_filter(
                settings=settings,
                key="invalidKey",  # type: ignore
                new_filter={"a": 1}
            )

    def test_update_filter_when_type_is_not_fetch_should_raise_value_error(self):
        settings = init_box_settings()
        with self.assertRaises(ValueError):
            _update_filter(
                settings=settings,
                key=BoxKeyEnum.TOTAL_VAT_DUE,  # CALCULATE type
                new_filter={"a": 1}
            )

    def test_update_filter_when_settings_as_json_string_should_still_work(self):
        settings_dict = init_box_settings()
        json_str = json.dumps(settings_dict)
        updated = _update_filter(
            settings=json_str,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            new_filter={"account": "Test VAT Account"}
        )
        self.assertEqual(
            updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"], {"account": "Test VAT Account"})

    def test_update_filter_when_filter_as_json_string_should_still_work(self):
        settings = init_box_settings()
        updated = _update_filter(
            settings=settings,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            # Pay attention, new_filter is JSON string not dictionary
            new_filter='{"account_type": "Tax"}'
        )
        self.assertEqual(
            updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"], {"account_type": "Tax"})

    def test_update_filter_when_filter_is_none_should_make_filter_empty_dict(self):
        settings = init_box_settings()
        updated = _update_filter(
            settings=settings,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            new_filter=None
        )
        self.assertEqual(updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"], {})

    def test_update_filter_when_filter_is_empty_string_should_make_filter_empty_dict(self):
        settings = init_box_settings()
        updated = _update_filter(
            settings=settings,
            key=BoxKeyEnum.VAT_DUE_SALES.value,
            new_filter=""
        )
        self.assertEqual(updated[BoxKeyEnum.VAT_DUE_SALES.value]["filter"], {})

    def test_update_filter_when_invalid_json_should_raise_json_decode_error(self):
        settings = init_box_settings()
        key = BoxKeyEnum.VAT_DUE_SALES.value
        invalid_json_filter = '{"supplier": "ABC"'  # Missing closing brace

        with self.assertRaises(json.JSONDecodeError):
            _update_filter(settings, key, invalid_json_filter)

    def test_update_filter_without_company_date_box_keys_should_call_update_filter_with_excluded_keys_in_call_argument(self):
        settings = init_box_settings()
        key = BoxKeyEnum.VAT_DUE_SALES.value
        new_filter = {"company": "X", "box_key": "Y",
                      "from_date": "2025-01-01"}

        with patch("making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings._update_filter") as mock_update_filter:
            update_filter_without_company_date_box_keys(
                settings, key, new_filter)

            mock_update_filter.assert_called_once_with(
                settings=settings,
                key=key,
                new_filter=new_filter,
                exclude_filter_keys=["from_date",
                                     "to_date", "box_key", "company", "show_line_items", "ignore_prepared_report"]
            )

    def test_update_filter_without_company_date_box_keys_when_unexpected_keys_are_present_should_save_only_allowed_fields(self):
        settings = init_box_settings()
        key = BoxKeyEnum.VAT_DUE_SALES.value

        updated = update_filter_without_company_date_box_keys(
            settings=settings,
            key=key,
            new_filter={
                "company": "Test Company",
                "from_date": "2025-01-01",
                "to_date": "2025-01-31",
                "account": ["Debtors - TC"],
                "account_type": "Tax",
                "voucher_type": "Sales Invoice",
                "tax_category": "Standard",
                "show_line_items": 1,
                "ignore_prepared_report": 1,
                "unexpected_key": "should not be saved",
            }
        )

        self.assertEqual(
            updated[key]["filter"],
            {
                "account": ["Debtors - TC"],
                "account_type": "Tax",
                "voucher_type": "Sales Invoice",
                "tax_category": "Standard",
            }
        )

    @patch("making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings.frappe.render_template")
    def test_render_settings_with_template_should_call_frappe_render_template_with_context(self, mock_render):
        # Arrange
        mock_render.return_value = "<html>Rendered</html>"
        settings = init_box_settings()
        metadata = get_box_metadata()
        merged_dictionary = {}
        for key in metadata.keys():
            merged_dictionary[key] = {**metadata[key], **settings[key]}

        # Act
        result = render_settings_with_template(settings)

        # Assert
        mock_render.assert_called_once_with(
            "making_tax_digital/templates/includes/box_settings_table.html",
            {"settings": merged_dictionary, "read_only": False}
        )
        self.assertEqual(result, "<html>Rendered</html>")

    def test_ensure_all_box_settings_exist_when_all_keys_present_should_not_raise(self):
        settings = init_box_settings()

        try:
            ensure_all_box_settings_exist(settings)
        except Exception:
            self.fail(
                "ensure_all_box_settings_exist raised unexpectedly with complete settings")

    def test_ensure_all_box_settings_exist_when_missing_keys_should_raise_validation_error(self):
        settings = init_box_settings()
        settings.pop("vatDueSales")

        with self.assertRaises(ValidationError) as context:
            ensure_all_box_settings_exist(settings)

        self.assertIn("Missing box settings for keys: vatDueSales",
                      str(context.exception))

    def test_ensure_all_box_settings_exist_when_input_is_json_string_should_still_validate(self):
        settings_dict = init_box_settings()
        json_string = json.dumps(settings_dict)

        try:
            ensure_all_box_settings_exist(json_string)
        except Exception:
            self.fail(
                "ensure_all_box_settings_exist raised unexpectedly with valid JSON input")

    def test_ensure_all_box_settings_exist_when_input_is_json_string_and_missing_keys_should_raise(self):
        settings_dict = init_box_settings()
        settings_dict.pop("netVatDue")
        json_string = json.dumps(settings_dict)

        with self.assertRaises(ValidationError) as context:
            ensure_all_box_settings_exist(json_string)

        self.assertIn("Missing box settings for keys: netVatDue",
                      str(context.exception))

    def test_ensure_filter_exists_for_each_mandatory_box_when_all_mandatory_fetch_boxes_have_filters_should_not_raise(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        try:
            ensure_filter_exists_for_each_mandatory_box(settings)
        except Exception:
            self.fail(
                "ensure_filter_exists_for_each_mandatory_box raised unexpectedly for valid filters")
            
    def test_ensure_filter_exists_for_each_mandatory_box_when_non_mandatory_fetch_box_has_no_filter_should_not_raise(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        # Now assign {} or None to non mandatory box filter
        settings[BoxKeyEnum.VAT_DUE_ACQUISITIONS]["filter"] = None
        settings[BoxKeyEnum.TOTAL_ACQUISITIONS_EX_VAT]["filter"] = {}
        settings[BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT]["filter"] = None

        try:
            ensure_filter_exists_for_each_mandatory_box(settings)
        except Exception:
            self.fail(
                "ensure_filter_exists_for_each_mandatory_box raised unexpectedly for non mandatory box filters")

    def test_ensure_filter_exists_for_each_mandatory_box_when_fetch_box_has_none_filter_should_raise(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        # Now assign None to vatDueSales filter
        settings["vatDueSales"]["filter"] = None

        with self.assertRaises(ValidationError) as context:
            ensure_filter_exists_for_each_mandatory_box(settings)

        self.assertIn(f"Missing or invalid filter for '{get_box_label_with_box_number('vatDueSales')}'", str(
            context.exception))

    def test_ensure_filter_exists_for_each_mandatory_box_when_fetch_box_has_empty_filter_dict_should_raise(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        # Now assign {} to vatDueSales filter
        settings["vatDueSales"]["filter"] = {}

        with self.assertRaises(ValidationError) as context:
            ensure_filter_exists_for_each_mandatory_box(settings)

        self.assertIn(f"Missing or invalid filter for '{get_box_label_with_box_number('vatDueSales')}'", str(
            context.exception))

    def test_ensure_filter_exists_for_each_mandatory_box_when_fetch_box_has_non_dict_filter_should_raise(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        settings["vatReclaimedCurrPeriod"]["filter"] = "invalid_filter_type"

        with self.assertRaises(ValidationError) as context:
            ensure_filter_exists_for_each_mandatory_box(settings)

        self.assertIn(f"Missing or invalid filter for '{get_box_label_with_box_number('vatReclaimedCurrPeriod')}'", str(
            context.exception))

    def test_ensure_filter_exists_for_each_mandatory_box_when_all_invalid_fetch_filters_should_raise_first(self):
        settings = init_box_settings()
        metadata = get_box_metadata()

        # Add filters with dummy values for all FETCH-type boxes
        for box_key, setting in settings.items():
            if metadata[box_key]["type"] == "FETCH":
                setting["filter"] = {"dummy_key": "dummy_value"}

        settings["vatDueSales"]["filter"] = None
        settings["vatDueAcquisitions"]["filter"] = {}

        with self.assertRaises(ValidationError) as context:
            ensure_filter_exists_for_each_mandatory_box(settings)

        # The first invalid key should be raised
        self.assertIn(f"Missing or invalid filter for '{get_box_label_with_box_number('vatDueSales')}'", str(
            context.exception))

    def test_clone_box_settings_when_input_is_dict_should_return_deep_copy(self):
        original = init_box_settings()
        clone = clone_box_settings(original)

        self.assertEqual(clone, original)
        self.assertIsNot(clone, original)
        self.assertIsNot(clone["vatDueSales"], original["vatDueSales"])

        # Modify clone to ensure original is unaffected
        clone["vatDueSales"]["filter"]["test"] = "value"
        self.assertNotIn("test", original["vatDueSales"]["filter"])

    def test_clone_box_settings_when_input_is_json_string_should_return_dict(self):
        original = init_box_settings()
        json_str = json.dumps(original)
        clone = clone_box_settings(json_str)

        self.assertIsInstance(clone, dict)
        self.assertEqual(clone, original)
        self.assertIsNot(clone, original)

        # Again, check deep copy behavior
        clone["vatDueSales"]["filter"]["example"] = "123"
        self.assertNotIn("example", original["vatDueSales"]["filter"])

    def test_get_box_setting_when_key_exists_should_return_deep_copy(self):
        settings = init_box_settings()
        box = get_box_setting(settings, "vatDueSales")

        self.assertEqual(box, settings["vatDueSales"])
        self.assertIsNot(box, settings["vatDueSales"])

        # Modify returned box to confirm original not affected
        box["filter"] = {"x": "y"}
        self.assertNotEqual(settings["vatDueSales"]["filter"], box["filter"])

    def test_get_box_setting_when_input_is_json_string_should_return_box(self):
        settings = init_box_settings()
        settings["vatDueSales"]["filter"] = {"test": "value"}
        json_str = json.dumps(settings)

        box = get_box_setting(json_str, "vatDueSales")
        self.assertEqual(box["filter"], {"test": "value"})

    def test_get_box_setting_when_key_does_not_exist_should_raise_key_error(self):
        settings = init_box_settings()
        with self.assertRaises(KeyError):
            get_box_setting(settings, "invalidBoxKey")

    def test_get_box_label_when_valid_key_should_return_label(self):
        box_key = BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT.value
        label = get_box_label(box_key)
        self.assertEqual(label, get_box_metadata()[box_key]["label"])

    def test_get_box_label_with_box_number_when_valid_key_should_return_label_with_box_number(self):
        box_key = BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT.value
        label_with_box = get_box_label_with_box_number(box_key)
        expected_label_part = get_box_metadata()[box_key]["label"]
        expected_box_part = get_box_metadata()[box_key]["box"]
        self.assertEqual(
            label_with_box, f"{expected_label_part} ({expected_box_part})")

    def test_get_box_label_when_invalid_key_should_raise_key_error(self):
        with self.assertRaises(KeyError):
            get_box_label("invalidKey")  # type: ignore

    def test_get_box_label_with_box_number_when_invalid_key_should_raise_key_error(self):
        with self.assertRaises(KeyError):
            get_box_label_with_box_number("invalidKey")  # type: ignore

    def test_is_calculated_box_when_box_key_of_calculated_box_is_passed_should_return_true(self):
        calculated_boxes = [BoxKeyEnum.TOTAL_VAT_DUE, BoxKeyEnum.NET_VAT_DUE]
        for key in calculated_boxes:
            result = is_calculated_box(key)
            self.assertTrue(result)

    def test_is_calculated_box_when_box_key_of_fetch_box_is_passed_should_return_false(self):
        fetched_boxes = [
            BoxKeyEnum.VAT_DUE_SALES,
            BoxKeyEnum.VAT_DUE_ACQUISITIONS,
            BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD,
            BoxKeyEnum.TOTAL_VALUE_SALES_EX_VAT,
            BoxKeyEnum.TOTAL_VALUE_PURCHASES_EX_VAT,
            BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT,
            BoxKeyEnum.TOTAL_ACQUISITIONS_EX_VAT
        ]
        for key in fetched_boxes:
            result = is_calculated_box(key)
            self.assertFalse(result)
