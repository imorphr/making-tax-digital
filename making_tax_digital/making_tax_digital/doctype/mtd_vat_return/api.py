import time
import frappe


@frappe.whitelist()
def prepare_return(return_name: str):
    """
    Prepares an MTD VAT Return by setting its date range and updating its status.
    
    Args:
        return_name (str): Name of the MTD VAT Return document.
    """
    doc = frappe.get_doc("MTD VAT Return", return_name)
    doc.prepare_return()

@frappe.whitelist()
def send_vat_return_to_hmrc(return_name: str):
    """
    Sends the MTD VAT Return to HMRC.
    
    Args:
        return_name (str): Name of the MTD VAT Return document.
    """
    doc = frappe.get_doc("MTD VAT Return", return_name)
    doc.send_vat_return_to_hmrc()