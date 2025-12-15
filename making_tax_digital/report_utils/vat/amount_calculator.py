from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Tuple

from frappe.utils import flt

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import AmountCalculationDirection, BoxKey, BoxKeyEnum


@dataclass
class AmountTotals:
    credit: float = 0.0
    debit: float = 0.0
    amount: float = 0.0


@dataclass
class GroupedAmountResult:
    box_amounts: Dict[str, AmountTotals] = field(default_factory=dict)
    account_amounts: Dict[Tuple[str, str],
                          AmountTotals] = field(default_factory=dict)


def populate_gl_entry_amount(row, amount_calculation_direction: AmountCalculationDirection):
    if amount_calculation_direction == "CREDIT_MINUS_DEBIT":
        row["amount"] = flt(row.get("credit", 0.0)) - \
            flt(row.get("debit", 0.0))
    elif amount_calculation_direction == "DEBIT_MINUS_CREDIT":
        row["amount"] = flt(row.get("debit", 0.0)) - \
            flt(row.get("credit", 0.0))


def populate_item_level_tax_rate_and_tax_amount_for_row(row):
    row["tax_rate"] = None
    row["tax_amount"] = None

    tax_rate = None
    # Give first priority to item level tax rate
    if row.get("item_level_tax_rate") is not None:
        tax_rate = row.get("item_level_tax_rate")
    elif row.get("invoice_level_tax_rate") is not None:
        tax_rate = row.get("invoice_level_tax_rate")

    row["tax_rate"] = tax_rate

    if tax_rate is not None:
        tax_amount = flt(row.get("item_amount")) * (flt(tax_rate) /
                                                    100.0) if row.get("item_amount") else None
        tax_amount = flt(tax_amount, 2)  # Rounding to 2 decimal places
        row["tax_amount"] = tax_amount


def get_box_and_account_level_amounts(data: list[dict]) -> GroupedAmountResult:
    """
    Calculates aggregated credit, debit, and amount at both box level and account level,
    considering each GL entry only once.

    Args:
        data (list[dict]): The original GL-entry-level data with child items. So GL-entry can be repetative.

    Returns:
        GroupedAmountResult: Object containing two dictionaries:
            - box_amounts: Totals per box_key
            - account_amounts: Totals per (box_key, account) pair
    """
    box_amounts: Dict[str, AmountTotals] = defaultdict(AmountTotals)
    account_amounts: Dict[Tuple[str, str],
                          AmountTotals] = defaultdict(AmountTotals)
    seen_gl_entries: set[str] = set()

    if data is not None:
        for row in data:
            gl_entry = row.get("gl_entry")
            # A single GL Entry can belong to multiple VAT boxes.
            # However, within a given box, the same GL Entry must be counted only once.
            # Therefore, the gl_entry_key is composed of (box_key + gl_entry).
            # This ensures within a box one gl entry is considered only once,
            # while still allowing the same GL Entry to appear in different boxes.
            gl_entry_key = f"{row.get('box_key')}::{gl_entry}" 
            if gl_entry_key in seen_gl_entries:
                continue

            seen_gl_entries.add(gl_entry_key)
            box_key = row.get("box_key")
            account = row.get("account")
            # Account key should include box key also because same account can appear in multiple boxes
            account_key = (box_key, account)

            credit = flt(row.get("credit"))
            debit = flt(row.get("debit"))
            amount = flt(row.get("amount"))

            box_amounts[box_key].credit += credit
            box_amounts[box_key].debit += debit
            box_amounts[box_key].amount += amount

            account_amounts[account_key].credit += credit
            account_amounts[account_key].debit += debit
            account_amounts[account_key].amount += amount

    box_amounts = apply_hmrc_rounding(box_amounts)
    return GroupedAmountResult(
        box_amounts=dict(box_amounts),
        account_amounts=dict(account_amounts)
    )


def get_total_vat_due_box3_amount(box_wise_amount: Dict[BoxKey, float]):
    box_1_amount = box_wise_amount.get(BoxKeyEnum.VAT_DUE_SALES.value) or 0
    box_2_amount = box_wise_amount.get(
        BoxKeyEnum.VAT_DUE_ACQUISITIONS.value) or 0
    total = box_1_amount + box_2_amount
    return flt(total, 2)


def get_net_vat_due_box5_amount(box_wise_amount: Dict[BoxKey, float]):
    box_3_amount = box_wise_amount.get(BoxKeyEnum.TOTAL_VAT_DUE.value) or 0
    box_4_amount = box_wise_amount.get(
        BoxKeyEnum.VAT_RECLAIMED_CURR_PERIOD.value) or 0
    total = abs(box_3_amount - box_4_amount)
    return flt(total, 2)


def apply_hmrc_rounding(box_amounts: Dict[str, AmountTotals]) -> Dict[str, AmountTotals]:
    """
    Applies HMRC rounding rules to box-level totals *only*.
    For Box 6 to 9, number should be whole number with only 00 allowed as decimal
    points. (ex. 145.00)
    And for the rest of the boxes 2 decimal pointsare allowed. (ex. 145.33)
    """
    BOXES_WITH_WHOLE_AMOUNT = {
        BoxKeyEnum.TOTAL_VALUE_SALES_EX_VAT,
        BoxKeyEnum.TOTAL_VALUE_PURCHASES_EX_VAT,
        BoxKeyEnum.TOTAL_VALUE_GOODS_SUPPLIED_EX_VAT,
        BoxKeyEnum.TOTAL_ACQUISITIONS_EX_VAT
    }

    for box_key, totals in box_amounts.items():
        if box_key in BOXES_WITH_WHOLE_AMOUNT:
            totals.credit = flt(round(totals.credit), 2)
            totals.debit = flt(round(totals.debit), 2)
            totals.amount = flt(round(totals.amount), 2)
        else:
            totals.credit = flt(totals.credit, 2)
            totals.debit = flt(totals.debit, 2)
            totals.amount = flt(totals.amount, 2)

    return box_amounts
