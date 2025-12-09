import frappe

TAXPAYER_DECLARATION_HEADER = "Declaration for Business"
TAXPAYER_DECLARATION_BODY = '''When you submit this VAT information you are making a legal declaration that the 
information is true and complete. A false declaration can result in prosecution.'''

AGENT_DECLARATION_HEADER = "Declaration for Agent"
AGENT_DECLARATION_BODY = '''I confirm that my client has received a copy of the information contained in this 
return and approved the information as being correct and complete to the best of 
their knowledge and belief.'''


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


@frappe.whitelist()
def get_declaration_text(company: str) -> dict:
    return {
        "business": {
            "header": TAXPAYER_DECLARATION_HEADER,
            "body": TAXPAYER_DECLARATION_BODY
        },
        "agent": {
            "header": AGENT_DECLARATION_HEADER,
            "body": AGENT_DECLARATION_BODY
        }
    }
