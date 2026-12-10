# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models

from .docuseal_client import PARAM_SECRET, PARAM_TEMPLATE, PARAM_TOKEN, PARAM_URL


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    tax_exemption_docuseal_url = fields.Char(
        string="DocuSeal URL", config_parameter=PARAM_URL
    )
    tax_exemption_docuseal_token = fields.Char(
        string="DocuSeal API Token", config_parameter=PARAM_TOKEN
    )
    tax_exemption_docuseal_template = fields.Char(
        string="Default Certificate Template",
        config_parameter=PARAM_TEMPLATE,
        help="DocuSeal template id used when a certificate names none.",
    )
    tax_exemption_docuseal_secret = fields.Char(
        string="Webhook Signing Secret",
        config_parameter=PARAM_SECRET,
        help="DocuSeal's webhook secret. Every webhook is refused until it " "is set.",
    )
