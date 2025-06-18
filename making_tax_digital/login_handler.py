import frappe
from making_tax_digital.api.mtd.fraud_prevention.mfa_login import update_latest_mfa_login

def on_login(login_manager):
    update_latest_mfa_login(login_manager.user)