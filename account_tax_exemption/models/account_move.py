# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "account.tax.exemption.mixin"]

    def _tax_exemption_applies(self):
        return self.is_sale_document(include_receipts=True) and self.state == "draft"

    def _tax_exemption_partner(self):
        return self.partner_id

    def _tax_exemption_state(self):
        return (self.partner_shipping_id or self.partner_id).state_id

    def _tax_exemption_date(self):
        return self.invoice_date or super()._tax_exemption_date()

    def _tax_exemption_exclude_move(self):
        return self

    @api.depends(
        "move_type", "partner_id", "partner_shipping_id", "invoice_date", "company_id"
    )
    def _compute_tax_exemption_id(self):
        # A posted document keeps the exemption it was issued under.
        return super(
            AccountMove, self.filtered(lambda m: m.state == "draft")
        )._compute_tax_exemption_id()

    @api.depends("tax_exemption_id", "partner_shipping_id", "partner_id")
    def _compute_tax_exemption_number(self):
        return super(
            AccountMove, self.filtered(lambda m: m.state == "draft")
        )._compute_tax_exemption_number()
