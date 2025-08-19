from enum import Enum

from making_tax_digital.making_tax_digital.doctype.company_mtd_setting.box_settings import get_all_box_keys_order_by_box_number, get_box_label_with_box_number, get_box_number, is_calculated_box
from making_tax_digital.report_utils.vat.amount_calculator import AmountTotals, GroupedAmountResult


class RecordType(Enum):
    BOX = "BOX"
    ACCOUNT = "ACCOUNT"
    GL_ENTRY = "GL_ENTRY"
    ITEM = "ITEM"


def group_data_hierarchically(data: list[dict], grouped_amount_result: GroupedAmountResult, show_line_items, show_missing_box_group, calculated_box_amount: dict) -> list[dict]:
    """Group VAT report data into hierarchical levels: BOX > ACCOUNT > GL_ENTRY > ITEM."""
    if not data:
        return []

    grouped_data = []
    seen = set()
    calculated_box_amount = calculated_box_amount or {}

    for row in data:
        box_key = row.get("box_key")
        box_description = row.get("box_description")
        account = row.get("account")
        gl_entry = row.get("gl_entry")
        item_code = row.get("item_code")

        # Unique names
        box_name = get_box_unique_name(box_key, box_description)
        # For uniqueness account key should consider box too. As same account can be present in multiple boxes
        account_name = f"{box_name}::ACCOUNT::{account}"
        # For uniqueness gl entry key should consider box + account
        gl_entry_name = f"{account_name}::GL_ENTRY::{gl_entry}"
        # For uniqueness item key should consider box + account + gl entry
        item_name = f"{gl_entry_name}::ITEM::{item_code}"

        # BOX level - Add box level group record if not seen
        if box_name not in seen:
            
            # Before adding current box group level record, check that any previous box is not skipped due to not having any record
            if show_missing_box_group:
                missing_box_group_rows = get_box_group_record_for_dataless_missing_boxes(seen, box_key, grouped_amount_result, calculated_box_amount)
                grouped_data.extend(missing_box_group_rows)


            seen.add(box_name)  # Add to seen set so it should not be repeat
            box_group_row = create_box_group_record(
                row, box_name, grouped_amount_result, calculated_box_amount)
            grouped_data.append(box_group_row)

        # Account level - Add account level group record if not seen
        if account_name not in seen:
            # Add to seen set so it should not be repeat
            seen.add(account_name)
            account_group_row = create_account_group_record(
                row, account_name, box_name, grouped_amount_result)
            grouped_data.append(account_group_row)

        # GL_ENTRY level - Add gl entry level group record if not seen
        if gl_entry_name not in seen:
            # Add to seen set so it should not be repeat
            seen.add(gl_entry_name)
            gl_entry_group_row = create_gl_entry_group_record(
                row, gl_entry_name, account_name)
            grouped_data.append(gl_entry_group_row)

        # ITEM level (always added) - ATTENTION: It will mutate original row
        if show_line_items == 1:
            row["record_type"] = RecordType.ITEM.value
            row["indent"] = 3
            row["entity_name"] = item_name
            row["parent_entity_name"] = gl_entry_name
            grouped_data.append(row)

    if show_missing_box_group:
        missing_box_group_rows = get_box_group_record_for_dataless_missing_boxes(seen, "check up to the last entry", grouped_amount_result, calculated_box_amount)
        grouped_data.extend(missing_box_group_rows)

    return grouped_data

def get_box_unique_name(box_key, box_description):
    return f"BOX_KEY::{box_key}::BOX::{box_description}"

def get_box_group_record_for_dataless_missing_boxes(seen_boxes, check_upto_box_key, grouped_amount_result, calculated_box_amount):
    missing_box_group_rows = []
    box_keys_order_by_box_number = get_all_box_keys_order_by_box_number()
    for bk in box_keys_order_by_box_number:
        if bk == check_upto_box_key:
            break

        bk_desc = get_box_label_with_box_number(bk)
        bk_name = get_box_unique_name(bk, bk_desc)

        if bk_name not in seen_boxes:
            seen_boxes.add(bk_name)
            missing_row = create_box_group_record_for_dataless_box(bk, bk_name, grouped_amount_result, calculated_box_amount)
            missing_box_group_rows.append(missing_row)
    
    return missing_box_group_rows


def create_box_group_record(row: dict, entity_name: str, grouped_amount_result: GroupedAmountResult, calculated_box_amount: dict) -> dict:
    box_key = row.get("box_key")
    box_level_amount = grouped_amount_result.box_amounts.get(box_key, AmountTotals())
    is_calculated = is_calculated_box(box_key)
    return {
        "record_type": RecordType.BOX.value,
        "indent": 0,
        "entity_name": entity_name,
        "parent_entity_name": None,
        "box_key": box_key,
        "box_number": row.get("box_number"),
        "box_description": row.get("box_description"),
        "credit": box_level_amount.credit if not is_calculated else None,
        "debit": box_level_amount.debit  if not is_calculated else None,
        "amount": box_level_amount.amount  if not is_calculated else calculated_box_amount.get(box_key, 0)
    }

def create_box_group_record_for_dataless_box(box_key: str, entity_name: str, grouped_amount_result: GroupedAmountResult, calculated_box_amount: dict) -> dict:
    row = {
        "box_key": box_key,
        "box_number": get_box_number(box_key),
        "box_description": get_box_label_with_box_number(box_key)
    }
    return create_box_group_record(row, entity_name, grouped_amount_result, calculated_box_amount)

def create_account_group_record(row: dict, entity_name: str, parent_entity_name: str, grouped_amount_result: GroupedAmountResult) -> dict:
    account_level_amount = grouped_amount_result.account_amounts[(
        row.get("box_key"), row.get("account"))]
    return {
        "record_type": RecordType.ACCOUNT.value,
        "indent": 1,
        "entity_name": entity_name,
        "parent_entity_name": parent_entity_name,
        "account": row.get("account"),
        "account_type": row.get("account_type"),
        "root_type": row.get("root_type"),
        "credit": account_level_amount.credit,
        "debit": account_level_amount.debit,
        "amount": account_level_amount.amount
    }


def create_gl_entry_group_record(row: dict, entity_name: str, parent_entity_name: str) -> dict:
    return {
        "record_type": RecordType.GL_ENTRY.value,
        "indent": 2,
        "entity_name": entity_name,
        "parent_entity_name": parent_entity_name,
        "gl_entry": row.get("gl_entry"),
        "posting_date": row.get("posting_date"),
        "voucher_type": row.get("voucher_type"),
        "voucher_subtype": row.get("voucher_subtype"),
        "voucher_no": row.get("voucher_no"),
        "taxes_and_charges": row.get("taxes_and_charges"),
        "taxes_and_charges_template_type": row.get("taxes_and_charges_template_type"),
        "tax_category": row.get("tax_category"),
        "credit": row.get("credit"),
        "debit": row.get("debit"),
        "amount": row.get("amount")
    }
