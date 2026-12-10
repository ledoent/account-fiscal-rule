# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountTaxExemptionReason(models.Model):
    _name = "account.tax.exemption.reason"
    _description = "Tax Exemption Reason"
    _order = "sequence, code"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        required=True,
        help="Reason letter from the Streamlined Sales Tax Certificate of "
        "Exemption. Avalara's entity use codes use the same letters.",
    )
    sequence = fields.Integer(default=10)
    report_category = fields.Selection(
        [
            ("government", "Government"),
            ("exempt_organization", "Exempt organization"),
            ("resale", "Resale"),
            ("agriculture", "Agriculture"),
            ("manufacturing", "Manufacturing"),
            ("direct_pay", "Direct pay"),
            ("other", "Other"),
        ],
        required=True,
        default="other",
        help="Bucket an exempt sale is reported under on a return.",
    )
    number_required = fields.Boolean(
        default=True,
        help="A certificate with this reason needs a permit, licence or "
        "registration number before it can be validated. Usually off for "
        "government purchasers.",
    )
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint(
        "UNIQUE(code)",
        "The exemption reason code must be unique.",
    )

    def _compute_display_name(self):
        for reason in self:
            reason.display_name = f"{reason.code} - {reason.name}"
