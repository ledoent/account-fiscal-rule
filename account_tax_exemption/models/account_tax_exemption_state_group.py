# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountTaxExemptionStateGroup(models.Model):
    _name = "account.tax.exemption.state.group"
    _description = "Group of States for Tax Exemptions"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    country_id = fields.Many2one("res.country", required=True)
    state_ids = fields.Many2many(
        "res.country.state",
        string="States",
        domain="[('country_id', '=', country_id)]",
    )
