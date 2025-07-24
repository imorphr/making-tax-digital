import copy
import json
from enum import Enum
from typing import List, TypedDict, Literal, Dict, Any, Optional, Union, cast

import frappe


class BoxKeyEnum(str, Enum):
    '''
    Enum version (for iteration, UI, export, etc.)
    '''
    VAT_DUE_SALES = "vatDueSales"
    VAT_DUE_ACQUISITIONS = "vatDueAcquisitions"
    TOTAL_VAT_DUE = "totalVatDue"
    VAT_RECLAIMED_CURR_PERIOD = "vatReclaimedCurrPeriod"
    NET_VAT_DUE = "netVatDue"
    TOTAL_VALUE_SALES_EX_VAT = "totalValueSalesExVAT"
    TOTAL_VALUE_PURCHASES_EX_VAT = "totalValuePurchasesExVAT"
    TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT = "totalValueGoodsSuppliedExVAT"
    TOTAL_ACQUISITIONS_EX_VAT = "totalAcquisitionsExVAT"


# Literal version (for type-safe function signatures)
# Note: Here keys should match the entries in BoxKeyEnum
BoxKey = Literal[
    "vatDueSales",
    "vatDueAcquisitions",
    "totalVatDue",
    "vatReclaimedCurrPeriod",
    "netVatDue",
    "totalValueSalesExVAT",
    "totalValuePurchasesExVAT",
    "totalValueGoodsSuppliedExVAT",
    "totalAcquisitionsExVAT"
]

BoxType = Literal["FETCH", "CALCULATE"]


class BoxSetting(TypedDict):
    box: str
    label: str
    description: str
    type: BoxType
    filter: Optional[Dict[str, Any]]
    calculation_description: Optional[str]


def get_default_box_settings() -> Dict[BoxKey, BoxSetting]:
    return {
        "vatDueSales": {
            "box": "Box 1",
            "label": "VAT Due Sales",
            "description": "VAT due on sales and other outputs",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "vatDueAcquisitions": {
            "box": "Box 2",
            "label": "VAT Due Acquisitions",
            "description": "VAT due on acquisitions from other EC Member States",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "totalVatDue": {
            "box": "Box 3",
            "label": "Total VAT Due",
            "description": "Total VAT due",
            "type": "CALCULATE",
            "filter": None,
            "calculation_description": "Box 1 + Box 2"
        },
        "vatReclaimedCurrPeriod": {
            "box": "Box 4",
            "label": "VAT Reclaimed Current Period",
            "description": "VAT reclaimed in current period on purchases and other inputs",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "netVatDue": {
            "box": "Box 5",
            "label": "Net Vat Due",
            "description": "Net VAT to be paid to Customs or reclaimed",
            "type": "CALCULATE",
            "filter": None,
            "calculation_description": "Box 3 - Box 4"
        },
        "totalValueSalesExVAT": {
            "box": "Box 6",
            "label": "Sales Excluding VAT",
            "description": "Total value of sales excluding VAT",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "totalValuePurchasesExVAT": {
            "box": "Box 7",
            "label": "Purchases Excluding VAT",
            "description": "Total value of purchases excluding VAT",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "totalValueGoodsSuppliedExVAT": {
            "box": "Box 8",
            "label": "Goods Supplied Excluding VAT",
            "description": "Total value of all goods supplied to other EC Member States",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        },
        "totalAcquisitionsExVAT": {
            "box": "Box 9",
            "label": "Acquisitions Excluding VAT",
            "description": "Total value of acquisitions from EC Member States",
            "type": "FETCH",
            "filter": {},
            "calculation_description": None
        }
    }


def update_filter(
    settings: Union[str, Dict[BoxKey, BoxSetting]],
    key: BoxKey,
    new_filter: Union[str, Dict[str, Any]],
    exclude_filter_keys: Optional[List[str]] = None
) -> Dict[BoxKey, BoxSetting]:
    settings = ensure_settings_dict(settings)
    new_filter = ensure_filter_dict(new_filter)
    if key not in settings:
        raise KeyError(f"Invalid box key: {key}")
    if settings[key]["type"] != "FETCH":
        raise ValueError(f"Box '{key}' is not of type FETCH")

    # Clean and exclude unwanted keys
    cleaned_filter = {}
    for k, v in new_filter.items():
        if exclude_filter_keys and k in exclude_filter_keys:
            continue
        if v is None:
            continue
        if isinstance(v, str) and not v.strip():
            continue
        if isinstance(v, list) and not v:
            continue
        cleaned_filter[k] = v

    settings[key]["filter"] = cleaned_filter
    return settings


def update_filter_without_company_date_box_keys(
    settings: Union[str, Dict[BoxKey, BoxSetting]],
    key: BoxKey,
    new_filter: Union[str, Dict[str, Any]]
) -> Dict[BoxKey, BoxSetting]:
    """Update filter while excluding date-related keys: 'from_date' and 'to_date'."""
    return update_filter(
        settings=settings,
        key=key,
        new_filter=new_filter,
        exclude_filter_keys=["from_date", "to_date", "box_key", "company"]
    )


def render_settings_with_template(settings: Union[str, Dict[BoxKey, BoxSetting]], read_only=False) -> str:
    settings = ensure_settings_dict(settings)
    return frappe.render_template("making_tax_digital/templates/includes/box_settings_table.html", {
        "settings": settings,
        "read_only": read_only
    })


def get_required_box_values() -> List[BoxKey]:
    settings = get_default_box_settings()

    boxes = [key for key, setting in settings.items() if setting["type"]
             == "FETCH"]

    return sorted(boxes, key=lambda key: settings[key]["box"])

def get_all_box_keys() -> List[BoxKey]:
    settings = get_default_box_settings()
    return sorted(settings, key=lambda key: settings[key]["box"])


def ensure_all_box_settings_exist(settings: Union[str, Dict[BoxKey, BoxSetting]]) -> None:
    """Raise ValidationError if any BoxKey is missing from the given settings dict."""
    settings = ensure_settings_dict(settings)
    required_keys: set[str] = set(get_default_box_settings().keys())
    provided_keys: set[str] = set(settings.keys())

    missing = required_keys - provided_keys

    if missing:
        missing_str = ", ".join(sorted(missing))
        raise frappe.ValidationError(
            f"Missing box settings for keys: {missing_str}")


def ensure_filter_exists_for_each_box(settings: Union[str, Dict[BoxKey, BoxSetting]]) -> None:
    """Raise ValidationError if any FETCH-type box is missing a valid filter."""
    settings = ensure_settings_dict(settings)
    for key, setting in settings.items():
        if setting["type"] == "FETCH":
            if "filter" not in setting or not isinstance(setting["filter"], dict) or not setting["filter"]:
                raise frappe.ValidationError(
                    f"Missing or invalid filter for box '{key}' ({setting['box']}). A non-empty filter is required for FETCH-type boxes."
                )


def clone_box_settings(settings: Union[str, Dict[BoxKey, BoxSetting]]) -> Dict[str, BoxSetting]:
    """Return a deep copy of the settings dict so the original remains unmodified."""
    if isinstance(settings, str):
        # Already fresh dict from deserialization
        return ensure_settings_dict(settings)
    return copy.deepcopy(settings)


def get_box_setting(settings: Union[str, Dict[BoxKey, BoxSetting]], key: BoxKey) -> BoxSetting:
    """Return a deep copy of the box setting for the given key."""
    settings = ensure_settings_dict(settings)
    if key not in settings:
        raise KeyError(f"Box key '{key}' not found in settings")
    return copy.deepcopy(settings[key])


def get_box_label(key: BoxKey) -> str:
    default_settings = get_default_box_settings()
    return default_settings[key]["label"]


def get_box_number(key: BoxKey) -> str:
    default_settings = get_default_box_settings()
    return default_settings[key]["box"]


def get_box_label_with_box_number(key: BoxKey) -> str:
    default_settings = get_default_box_settings()
    return f"{default_settings[key]['label']} ({default_settings[key]['box']})"


def ensure_settings_dict(
    settings: Union[str, Dict[BoxKey, BoxSetting]]
) -> Dict[BoxKey, BoxSetting]:
    """Ensure the input is a BoxSetting dict. If it's a JSON string, parse it."""
    if isinstance(settings, str):
        parsed = json.loads(settings)
        return cast(Dict[BoxKey, BoxSetting], parsed)
    return settings


def ensure_filter_dict(
    filter: Union[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """Ensure the input is a BoxSetting dict. If it's a JSON string, parse it."""
    if filter is None or filter == "":
        return {}
    if isinstance(filter, str):
        parsed = json.loads(filter)
        return cast(Dict[str, Any], parsed)
    return filter
