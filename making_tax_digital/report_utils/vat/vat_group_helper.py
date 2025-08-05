from enum import Enum

from making_tax_digital.report_utils.vat.amount_calculator import GroupedAmountResult


class RecordType(Enum):
    BOX = "BOX"
    ACCOUNT = "ACCOUNT"
    GL_ENTRY = "GL_ENTRY"
    ITEM = "ITEM"


def group_data_hierarchically(data: list[dict], grouped_amount_result: GroupedAmountResult, show_line_items) -> list[dict]:
    """Group VAT report data into hierarchical levels: BOX > ACCOUNT > GL_ENTRY > ITEM."""
    if not data:
        return []

    grouped_data = []
    seen = set()

    for row in data:
        box_key = row.get("box_key")
        box_description = row.get("box_description")
        account = row.get("account")
        gl_entry = row.get("gl_entry")
        item_code = row.get("item_code")

        # Unique names
        box_name = f"BOX_KEY::{box_key}::BOX::{box_description}"
        # For uniqueness account key should consider box too. As same account can be present in multiple boxes
        account_name = f"{box_name}::ACCOUNT::{account}"
        # For uniqueness gl entry key should consider box + account
        gl_entry_name = f"{account_name}::GL_ENTRY::{gl_entry}"
        # For uniqueness item key should consider box + account + gl entry
        item_name = f"{gl_entry_name}::ITEM::{item_code}"

        # BOX level - Add box level group record if not seen
        if box_name not in seen:
            seen.add(box_name)  # Add to seen set so it should not be repeat
            box_group_row = create_box_group_record(
                row, box_name, grouped_amount_result)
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

    return grouped_data


def create_box_group_record(row: dict, entity_name: str, grouped_amount_result: GroupedAmountResult) -> dict:
    box_key = row.get("box_key")
    box_level_amount = grouped_amount_result.box_amounts[box_key]
    return {
        "record_type": RecordType.BOX.value,
        "indent": 0,
        "entity_name": entity_name,
        "parent_entity_name": None,
        "box_key": box_key,
        "box_number": row.get("box_number"),
        "box_description": row.get("box_description"),
        "credit": box_level_amount.credit,
        "debit": box_level_amount.debit,
        "amount": box_level_amount.amount
    }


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
