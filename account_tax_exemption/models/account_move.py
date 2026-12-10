# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

SNAPSHOT_FIELDS = ("tax_exemption_id", "tax_exemption_number")


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "account.tax.exemption.mixin"]

    def _tax_exemption_applies(self):
        return self.is_sale_document(include_receipts=True)

    def _tax_exemption_partner(self):
        return self.partner_id

    def _tax_exemption_state(self):
        return (self.partner_shipping_id or self.partner_id).state_id

    def _tax_exemption_date(self):
        return self.invoice_date or super()._tax_exemption_date()

    def _tax_exemption_exclude_move(self):
        return self

    def _tax_exemption_reversing(self):
        """A credit note carries the exemption of the invoice it reverses."""
        return self.filtered(
            lambda m: m.move_type == "out_refund" and m.reversed_entry_id
        )

    @api.depends(
        "move_type",
        "partner_id",
        "partner_shipping_id",
        "invoice_date",
        "company_id",
        "reversed_entry_id",
    )
    def _compute_tax_exemption_id(self):
        # A posted document keeps the exemption it was issued under.
        drafts = self.filtered(lambda m: m.state == "draft")
        refunds = drafts._tax_exemption_reversing()
        for refund in refunds:
            refund.tax_exemption_id = refund.reversed_entry_id.tax_exemption_id
        return super(AccountMove, drafts - refunds)._compute_tax_exemption_id()

    @api.depends("tax_exemption_id", "partner_shipping_id", "partner_id")
    def _compute_tax_exemption_number(self):
        drafts = self.filtered(lambda m: m.state == "draft")
        refunds = drafts._tax_exemption_reversing()
        for refund in refunds:
            refund.tax_exemption_number = refund.reversed_entry_id.tax_exemption_number
        return super(AccountMove, drafts - refunds)._compute_tax_exemption_number()

    def write(self, vals):
        if set(SNAPSHOT_FIELDS) & set(vals) and any(m.state != "draft" for m in self):
            raise UserError(
                self.env._("A posted document keeps the exemption it was issued under.")
            )
        return super().write(vals)

    def _post(self, soft=True):
        for move in self.filtered("tax_exemption_id") - self._tax_exemption_reversing():
            move._check_tax_exemption_applies()
        return super()._post(soft=soft)

    def _check_tax_exemption_applies(self):
        """The certificate still exempts this invoice on the date it is posted:
        valid, covering the ship-to state, of this company, not used up."""
        self.ensure_one()
        applicable = (
            self.env["account.tax.exemption"]
            .sudo()
            ._applicable(
                self._tax_exemption_partner(),
                self._tax_exemption_state(),
                self.invoice_date or fields.Date.context_today(self),
                company=self.company_id,
                exclude_move=self,
            )
        )
        if self.tax_exemption_id not in applicable:
            raise UserError(
                self.env._(
                    "%(exemption)s does not exempt %(move)s on its invoice date: "
                    "it must be valid then, cover %(state)s, and not already be "
                    "used. Change or remove it before posting.",
                    exemption=self.tax_exemption_id.display_name,
                    move=self.display_name,
                    state=self._tax_exemption_state().name or "-",
                )
            )
