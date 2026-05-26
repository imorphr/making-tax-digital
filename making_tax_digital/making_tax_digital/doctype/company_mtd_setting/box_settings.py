# Copyright (c) 2025, Vimal Patel and contributors
# For license information, please see license.txt

import copy
import json
from enum import Enum
from typing import List, TypedDict, Literal, Dict, Any, Optional, Union, cast

import frappe
from making_tax_digital.report_utils.vat.white_listed_vat_box_setting_report_filter_keys import (
    get_allowed_box_setting_report_filter_keys,
)

# Box   Meaning                             Notes
# 1     VAT due on sales (outputs)          Includes reverse charge
# 2     VAT due on EU acquisitions          Mostly North Ireland only now
# 3     Total VAT due                       Box 1 + Box 2
# 4     VAT reclaimable (inputs)            Includes import VAT
# 5     Net VAT payable                     Box 3 − Box 4
# 6     Total sales value (excl VAT)        All outputs
# 7     Total purchases value (excl VAT)    All inputs
# 8     Value of goods sold to EU           North Ireland only
# 9     Value of goods bought from EU       North Ireland only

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


# Literal form of BoxKeyEnum(for type-safe function signatures)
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
AmountCalculationDirection = Literal["CREDIT_MINUS_DEBIT",
                                     "DEBIT_MINUS_CREDIT"]

MANDATORY_BOXES = [
    BoxKeyEnum.VAT_DUE_SALES,
    BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD,
    BoxKeyEnum.TOTAL_VALUE_SALES_EX_VAT,
    BoxKeyEnum.TOTAL_VALUE_PURCHASES_EX_VAT
]

class BoxMetadata(TypedDict):
    box: str
    label: str
    description: str
    type: BoxType
    calculation_description: Optional[str]
    amount_calculation_direction: Optional[AmountCalculationDirection]


class BoxSettings(TypedDict):
    filter: Optional[Dict[str, Any]]


def get_box_metadata() -> Dict[BoxKey, BoxMetadata]:
    return {
        "vatDueSales": {
            "box": "Box 1",
            "label": "VAT Due Sales",
            "description": "VAT due in the period on sales and other outputs",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "CREDIT_MINUS_DEBIT"
        },
        "vatDueAcquisitions": {
            "box": "Box 2",
            "label": "VAT Due Acquisitions In NIR",
            "description": "VAT due in the period on acquisitions of goods made in Northern Ireland from EU member states",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "DEBIT_MINUS_CREDIT"
        },
        "totalVatDue": {
            "box": "Box 3",
            "label": "Total VAT Due",
            "description": "Total VAT due",
            "type": "CALCULATE",
            "calculation_description": "Box 1 + Box 2"
        },
        "vatReclaimedCurrPeriod": {
            "box": "Box 4",
            "label": "VAT Reclaimed Current Period",
            "description": "VAT reclaimed in the period on purchases and other inputs (including acquisitions from the EU)",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "DEBIT_MINUS_CREDIT"
        },
        "netVatDue": {
            "box": "Box 5",
            "label": "Net Vat Due",
            "description": "Net VAT to be paid to HMRC or reclaimed",
            "type": "CALCULATE",
            "calculation_description": "Difference of Box 3 and Box 4"
        },
        "totalValueSalesExVAT": {
            "box": "Box 6",
            "label": "Sales Excluding VAT",
            "description": "Total value of sales and all other outputs excluding any VAT",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "CREDIT_MINUS_DEBIT"
        },
        "totalValuePurchasesExVAT": {
            "box": "Box 7",
            "label": "Purchases Excluding VAT",
            "description": "Total value of purchases and all other inputs excluding any VAT",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "DEBIT_MINUS_CREDIT"
        },
        "totalValueGoodsSuppliedExVAT": {
            "box": "Box 8",
            "label": "Goods Supplied Excluding VAT From NIR To EU",
            "description": "Total value of all supplies of goods and related costs, excluding any VAT, from Northern Ireland to EU member states",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "CREDIT_MINUS_DEBIT"
        },
        "totalAcquisitionsExVAT": {
            "box": "Box 9",
            "label": "Acquisitions Excluding VAT From EU To NIR",
            "description": "Total value of acquisitions of goods and related costs, excluding any VAT, in Northern Ireland from EU member states",
            "type": "FETCH",
            "calculation_description": None,
            "amount_calculation_direction": "DEBIT_MINUS_CREDIT"
        }
    }


def init_box_settings() -> Dict[BoxKey, BoxSettings]:
    """Initialize box settings with default values."""
    metadata = get_box_metadata()
    settings: Dict[BoxKey, BoxSettings] = {}
    for key, meta in metadata.items():
        settings[key] = {
            # Initialize filter
            "filter": {} if meta["type"] == "FETCH" else None
        }
    return settings


def _update_filter(
    settings: Union[str, Dict[BoxKey, BoxSettings]],
    key: BoxKey,
    new_filter: Union[str, Dict[str, Any]],
    exclude_filter_keys: Optional[List[str]] = None
) -> Dict[BoxKey, BoxSettings]:
    """Internal helper for box setting filter updates. Do not call from outside this module."""
    settings = ensure_settings_dict(settings)
    new_filter = ensure_filter_dict(new_filter)
    metadata = get_box_metadata()
    if key not in settings:
        raise KeyError(f"Invalid box key: {key}")
    if metadata[key]["type"] != "FETCH":
        raise ValueError(f"Box '{key}' is not of type FETCH")

    # Clean and exclude unwanted keys
    cleaned_filter = {}
    for k, v in new_filter.items():
        if exclude_filter_keys and k in exclude_filter_keys:
            continue
        if k not in get_allowed_box_setting_report_filter_keys():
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
    settings: Union[str, Dict[BoxKey, BoxSettings]],
    key: BoxKey,
    new_filter: Union[str, Dict[str, Any]]
) -> Dict[BoxKey, BoxSettings]:
    """Update filter with only the supported saved business filter fields."""
    return _update_filter(
        settings=settings,
        key=key,
        new_filter=new_filter,
        exclude_filter_keys=["from_date", "to_date",
                             "box_key", "company", "show_line_items", "ignore_prepared_report"]
    )

def render_settings_with_template(settings: Union[str, Dict[BoxKey, BoxSettings]], read_only=False) -> str:
    metadata = get_box_metadata()
    settings = ensure_settings_dict(settings)
    merged_settings = copy.deepcopy(metadata)

    # Merge metadata with settings and send the merged object to the template
    # So inside template we can access both metadata and settings in single object
    for key in metadata:
        if key in settings and 'filter' in settings[key]:
            merged_settings[key]['filter'] = settings[key]['filter']

    
    # Template path is not taken from user input or template is not user-controlled.
    return frappe.render_template("making_tax_digital/templates/includes/box_settings_table.html", { # nosemgrep
        "settings": merged_settings,
        "read_only": read_only
    })


def get_box_keys_of_type_fetch() -> List[BoxKey]:
    settings = get_box_metadata()

    boxes = [key for key, setting in settings.items() if setting["type"]
             == "FETCH"]

    return sorted(boxes, key=lambda key: settings[key]["box"])


def get_all_box_keys_order_by_box_number() -> List[BoxKey]:
    settings = get_box_metadata()
    return sorted(settings, key=lambda key: settings[key]["box"])


def get_box_key_from_box_number(box_number: str) -> str:
    settings = get_box_metadata()
    box_key = next(
        (key for key, value in settings.items() if value['box'] == box_number),
        None  # default if no match found
    )
    return box_key


def ensure_all_box_settings_exist(settings: Union[str, Dict[BoxKey, BoxSettings]]) -> None:
    """Raise ValidationError if any BoxKey is missing from the given settings dict."""
    settings = ensure_settings_dict(settings)
    required_keys: set[str] = set(get_box_metadata().keys())
    provided_keys: set[str] = set(settings.keys())

    missing = required_keys - provided_keys

    if missing:
        missing_str = ", ".join(sorted(missing))
        frappe.throw(
            f"Missing box settings for keys: {missing_str}")


def ensure_filter_exists_for_each_mandatory_box(settings: Union[str, Dict[BoxKey, BoxSettings]]) -> None:
    """Raise ValidationError if any FETCH-type box is missing a valid filter."""
    settings = ensure_settings_dict(settings)
    metadata = get_box_metadata()
    for key in metadata.keys():
        if metadata[key]["type"] == "FETCH" and key in MANDATORY_BOXES:
            if key not in settings or "filter" not in settings[key] or not settings[key]["filter"] or not isinstance(settings[key]["filter"], dict):
                frappe.throw(
                    f"Missing or invalid filter for '{get_box_label_with_box_number(key)}'. Please go to 'Company MTD Setting' and configure box filters."
                )


def clone_box_settings(settings: Union[str, Dict[BoxKey, BoxSettings]]) -> Dict[str, BoxSettings]:
    """Return a deep copy of the settings dict so the original remains unmodified."""
    if isinstance(settings, str):
        # Already fresh dict from deserialization
        return ensure_settings_dict(settings)
    return copy.deepcopy(settings)


def get_box_setting(settings: Union[str, Dict[BoxKey, BoxSettings]], key: BoxKey) -> BoxSettings:
    """Return a deep copy of the box setting for the given key."""
    settings = ensure_settings_dict(settings)
    if key not in settings:
        raise KeyError(f"Box key '{key}' not found in settings")
    return copy.deepcopy(settings[key])


def get_box_label(key: BoxKey) -> str:
    metadata = get_box_metadata()
    return metadata[key]["label"]


def get_box_number(key: BoxKey) -> str:
    metadata = get_box_metadata()
    return metadata[key]["box"]


def get_box_label_with_box_number(key: BoxKey) -> str:
    metadata = get_box_metadata()
    return f"{metadata[key]['label']} ({metadata[key]['box']})"


def is_calculated_box(key: BoxKey) -> bool:
    metadata = get_box_metadata()
    return metadata[key]["type"] == "CALCULATE"


def ensure_settings_dict(
    settings: Union[str, Dict[BoxKey, BoxSettings]]
) -> Dict[BoxKey, BoxSettings]:
    """Ensure the input is a BoxSetting dict. If it's a JSON string, parse it."""
    if isinstance(settings, str):
        parsed = json.loads(settings)
        return cast(Dict[BoxKey, BoxSettings], parsed)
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
