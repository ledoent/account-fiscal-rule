# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class AccountTaxExemptionLine(models.Model):
    _name = "account.tax.exemption.line"
    _description = "Tax Exemption Number for One State"
    _order = "exemption_id, state_id"

    exemption_id = fields.Many2one(
        "account.tax.exemption", required=True, ondelete="cascade", index=True
    )
    state_id = fields.Many2one("res.country.state", required=True)
    number = fields.Char(required=True)

    _sql_constraints = [
        (
            "state_unique",
            "UNIQUE(exemption_id, state_id)",
            "A certificate has one number per state.",
        ),
    ]

    # A valid certificate stays fully completed when its lines change directly.
    @api.constrains("state_id", "number")
    def _check_exemption_complete(self):
        self.exemption_id._check_complete_when_valid()

    def unlink(self):
        exemptions = self.exemption_id
        res = super().unlink()
        exemptions._check_complete_when_valid()
        return res
