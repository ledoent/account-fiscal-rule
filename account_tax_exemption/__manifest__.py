# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Tax Exemption Certificates",
    "version": "18.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Provider-neutral customer sales-tax exemption certificates",
    "author": "Ledo Enterprises, Odoo Community Association (OCA)",
    "maintainers": ["dnplkndll"],
    "website": "https://github.com/OCA/account-fiscal-rule",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "security/account_tax_exemption_security.xml",
        "data/account_tax_exemption_reason_data.xml",
        "data/ir_cron.xml",
        "views/account_tax_exemption_views.xml",
        "views/account_tax_exemption_reason_views.xml",
        "views/account_tax_exemption_state_group_views.xml",
        "views/res_partner_views.xml",
        "views/account_move_views.xml",
        "views/menus.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "installable": True,
}
