import time
import frappe


@frappe.whitelist()
def prepare_return(return_name: str):
    """
    Prepares an MTD VAT Return by setting its date range and updating its status.
    
    Args:
        return_name (str): Name of the MTD VAT Return document.
        from_date (str): Start date of the return period (in YYYY-MM-DD format).
        to_date (str): End date of the return period (in YYYY-MM-DD format).
    """
    doc = frappe.get_doc("MTD VAT Return", return_name)
    doc.prepare_return()