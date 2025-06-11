import re
import frappe
from frappe import _

class DisplayHeaderValidator:
    def __init__(self, label: str, raw_value: str, required_keys: list[str]):
        """
        :param label: Just used for error messages (e.g. "Gov-Client-Screens")
        :param raw_value: The raw header string, e.g. "width=1920&height=1080"
        :param required_keys: Keys expected in the header (e.g. ["width", "height"])
        """
        self.label = label
        self.raw_value = raw_value
        self.required_keys = required_keys
        self.parsed_data = {}

    def parse(self):
        parts = self.raw_value.split('&')
        for part in parts:
            if '=' not in part:
                frappe.throw(_("{0} contains invalid key-value format: {1}").format(self.label, part), frappe.ValidationError)
            key, value = part.split('=', 1)
            self.parsed_data[key.strip()] = value.strip()

    def validate(self):
        self.parse()

        for key in self.required_keys:
            value = self.parsed_data.get(key)
            if not value:
                frappe.throw(_("{0} is missing or empty in {1}").format(key, self.label), frappe.ValidationError)

        for key in ['width', 'height']:
            if key in self.required_keys:
                if not re.fullmatch(r'\d+', self.parsed_data[key]):
                    frappe.throw(_("{0} in {1} must be a positive whole number: {2}").format(
                        key, self.label, self.parsed_data[key]), frappe.ValidationError)

        if 'scaling-factor' in self.required_keys:
            try:
                float(self.parsed_data['scaling-factor'])
            except ValueError:
                frappe.throw(_("scaling-factor in {0} must be a decimal number").format(self.label), frappe.ValidationError)

        if 'colour-depth' in self.required_keys:
            try:
                int(self.parsed_data['colour-depth'])
            except ValueError:
                frappe.throw(_("colour-depth in {0} must be an integer").format(self.label), frappe.ValidationError)

    def get_data(self) -> dict:
        return self.parsed_data