import logging

import frappe


def get_mtd_logger():
    logger = frappe.logger("mtd_app", allow_site=True)
    level = logger.getEffectiveLevel()
    # Ensure that mtd logger level is atlease INFO
    if level > logging.INFO:
        logger.setLevel(logging.INFO)
    return logger