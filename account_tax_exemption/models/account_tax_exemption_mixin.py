# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountTaxExemptionMixin(models.AbstractModel):
    """The exemption a sales document was issued under.

    The inheriting model supplies the purchaser, the state and the date, and
    redeclares ``_compute_tax_exemption_id`` with its own ``@api.depends``.
    The value is a snapshot: validating or revoking a certificate later does
    not change documents already issued.
    """

    _name = "account.tax.exemption.mixin"
    _description = "Tax Exemption on a Sales Document"

    tax_exemption_id = fields.Many2one(
        "account.tax.exemption",
        string="Tax Exemption",
        compute="_compute_tax_exemption_id",
        store=True,
        readonly=False,
        copy=False,
        index="btree_not_null",
        check_company=True,
    )
    tax_exemption_reason_id = fields.Many2one(
        related="tax_exemption_id.reason_id", string="Exemption Reason"
    )
    tax_exemption_number = fields.Char(
        compute="_compute_tax_exemption_number",
        store=True,
        readonly=False,
        copy=False,
        string="Exemption Number",
    )

    def _tax_exemption_applies(self):
        return True

    def _tax_exemption_partner(self):
        raise NotImplementedError()

    def _tax_exemption_state(self):
        raise NotImplementedError()

    def _tax_exemption_date(self):
        return fields.Date.context_today(self)

    def _tax_exemption_exclude_move(self):
        return self.env["account.move"]

    def _compute_tax_exemption_id(self):
        Exemption = self.env["account.tax.exemption"]
        for rec in self:
            if not rec._tax_exemption_applies():
                rec.tax_exemption_id = False
                continue
            rec.tax_exemption_id = Exemption._resolve(
                rec._tax_exemption_partner(),
                rec._tax_exemption_state(),
                rec._tax_exemption_date(),
                company=rec.company_id,
                exclude_move=rec._tax_exemption_exclude_move(),
            )

    def _compute_tax_exemption_number(self):
        for rec in self:
            exemption = rec.tax_exemption_id
            rec.tax_exemption_number = (
                exemption._number_for_state(rec._tax_exemption_state())
                if exemption
                else False
            )
