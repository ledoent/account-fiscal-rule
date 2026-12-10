# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tools.sql import column_exists, create_column


def pre_init_hook(env):
    """Create the invoice columns empty, so installing does not compute an
    exemption for every existing account.move (none can have one yet)."""
    for column, kind in (
        ("tax_exemption_id", "int4"),
        ("tax_exemption_number", "varchar"),
    ):
        if not column_exists(env.cr, "account_move", column):
            create_column(env.cr, "account_move", column, kind)
