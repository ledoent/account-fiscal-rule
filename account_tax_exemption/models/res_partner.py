# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    tax_exemption_ids = fields.One2many(
        "account.tax.exemption", "partner_id", string="Tax Exemptions"
    )
    tax_exemption_count = fields.Integer(compute="_compute_tax_exemption_count")

    def _compute_tax_exemption_count(self):
        groups = self.env["account.tax.exemption"]._read_group(
            [("partner_id", "in", self.commercial_partner_id.ids)],
            ["partner_id"],
            ["__count"],
        )
        counts = {partner.id: count for partner, count in groups}
        for partner in self:
            partner.tax_exemption_count = counts.get(
                partner.commercial_partner_id.id, 0
            )

    def action_view_tax_exemptions(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account_tax_exemption.action_account_tax_exemption"
        )
        partner = self.commercial_partner_id
        action["domain"] = [("partner_id", "=", partner.id)]
        action["context"] = {"default_partner_id": partner.id}
        return action
