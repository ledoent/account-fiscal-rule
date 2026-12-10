# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Tax Exemption Certificates - DocuSeal",
    "version": "18.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Purchasers sign tax exemption certificates in DocuSeal",
    "author": "Ledo Enterprises, Odoo Community Association (OCA)",
    "maintainers": ["dnplkndll"],
    "website": "https://github.com/OCA/account-fiscal-rule",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_tax_exemption"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "views/res_config_settings_views.xml",
        "views/account_tax_exemption_views.xml",
    ],
    "installable": True,
}
