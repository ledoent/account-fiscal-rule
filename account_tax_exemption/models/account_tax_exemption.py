# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class AccountTaxExemption(models.Model):
    """A customer's sales-tax exemption certificate.

    Provider-neutral: it records what the purchaser certified and whether the
    seller accepted it. Deciding what an exemption does to a tax calculation
    is left to whatever computes tax (a tax provider, a fiscal position, a
    rate engine); they ask ``_resolve``.
    """

    _name = "account.tax.exemption"
    _description = "Tax Exemption Certificate"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "partner_id, effective_date desc, id desc"
    _check_company_auto = True
    # What a signature or upload integration may set through _ingest_signed.
    _ingest_fields = (
        "number",
        "number_type",
        "signer_name",
        "signed_date",
        "effective_date",
        "expiry_date",
        "reason_id",
        "state_ids",
        "line_ids",
    )

    name = fields.Char(compute="_compute_name", store=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Purchaser",
        required=True,
        index=True,
        tracking=True,
        check_company=True,
        help="The legal entity the certificate is issued to. A contact is "
        "replaced by its commercial entity on save.",
    )
    reason_id = fields.Many2one(
        "account.tax.exemption.reason",
        string="Reason",
        tracking=True,
    )
    country_id = fields.Many2one(
        "res.country",
        default=lambda self: self.env.company.country_id,
    )
    state_group_id = fields.Many2one(
        "account.tax.exemption.state.group",
        string="Group of States",
        domain="[('country_id', '=', country_id)]",
    )
    state_ids = fields.Many2many(
        "res.country.state",
        string="States Covered",
        domain="[('country_id', '=', country_id)]",
        tracking=True,
    )
    line_ids = fields.One2many(
        "account.tax.exemption.line",
        "exemption_id",
        string="Per-State Numbers",
        help="Only where a state has its own number; otherwise the "
        "certificate number applies to every state covered.",
    )
    number = fields.Char(tracking=True)
    number_type = fields.Selection(
        [
            ("exemption_number", "Exemption number / permit"),
            ("fein", "FEIN"),
            ("state_id", "State registration"),
            ("foreign_diplomat", "Foreign diplomat number"),
            ("drivers_license", "Driver's license number"),
            ("other", "Other"),
        ],
        default="exemption_number",
    )
    scope = fields.Selection(
        [("blanket", "Blanket"), ("single", "Single purchase")],
        default="blanket",
        required=True,
        tracking=True,
        help="A single-purchase certificate exempts one posted invoice.",
    )
    effective_date = fields.Date(
        default=fields.Date.context_today, required=True, tracking=True
    )
    expiry_date = fields.Date(
        tracking=True, help="Leave empty if the certificate does not expire."
    )
    signer_name = fields.Char()
    signed_date = fields.Date()
    document = fields.Binary(string="Certificate", attachment=True, copy=False)
    document_filename = fields.Char(copy=False)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("signed", "Signed"),
            ("valid", "Valid"),
            ("expired", "Expired"),
            ("revoked", "Revoked"),
        ],
        default="draft",
        required=True,
        tracking=True,
        copy=False,
        help="Signed means the purchaser completed it; only Valid exempts. "
        "Anything able to create a certificate can mark it signed, so a "
        "person validates it.",
    )
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        help="Leave empty to use the certificate in every company.",
    )
    move_ids = fields.One2many("account.move", "tax_exemption_id", readonly=True)
    move_count = fields.Integer(compute="_compute_move_count")
    notes = fields.Text()

    @api.depends("partner_id", "reason_id", "number")
    def _compute_name(self):
        for rec in self:
            parts = [rec.partner_id.display_name, rec.reason_id.name, rec.number]
            rec.name = " - ".join(p for p in parts if p) or self.env._("New")

    @api.depends("move_ids")
    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    @api.onchange("state_group_id")
    def _onchange_state_group_id(self):
        if self.state_group_id:
            self.state_ids = [Command.link(s.id) for s in self.state_group_id.state_ids]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._commercial_partner_vals(vals)
            if vals.get("state") == "valid":
                self._check_can_validate()
        return super().create(vals_list)

    def write(self, vals):
        self._commercial_partner_vals(vals)
        if vals.get("state") == "valid":
            self._check_can_validate()
        return super().write(vals)

    def _check_can_validate(self):
        """Accepting a certificate is the seller's review step: a manager's."""
        if not (
            self.env.su or self.env.user.has_group("account.group_account_manager")
        ):
            raise AccessError(
                self.env._("Only an accounting manager can validate a certificate.")
            )

    def _commercial_partner_vals(self, vals):
        if vals.get("partner_id"):
            partner = self.env["res.partner"].browse(vals["partner_id"])
            vals["partner_id"] = partner.commercial_partner_id.id

    @api.constrains("effective_date", "expiry_date")
    def _check_dates(self):
        for rec in self:
            if rec.expiry_date and rec.effective_date > rec.expiry_date:
                raise ValidationError(
                    self.env._("Effective date must be on or before the expiry date.")
                )

    @api.constrains("state", "reason_id", "state_ids", "number", "line_ids")
    def _check_complete_when_valid(self):
        for rec in self.filtered(lambda r: r.state == "valid"):
            missing = rec._missing_for_validation()
            if missing:
                raise ValidationError(
                    self.env._(
                        "%(name)s is missing %(missing)s.",
                        name=rec.display_name,
                        missing=", ".join(missing),
                    )
                )

    def _missing_for_validation(self):
        """The 'fully completed' test a seller must apply before accepting."""
        self.ensure_one()
        missing = []
        if not self.reason_id:
            missing.append(self.env._("a reason"))
        if not self.state_ids:
            missing.append(self.env._("a state covered"))
        if self.reason_id.number_required and not self.number:
            unnumbered = self.state_ids - self.line_ids.state_id
            if unnumbered:
                missing.append(
                    self.env._(
                        "an exemption number for %(states)s",
                        states=", ".join(unnumbered.mapped("code")),
                    )
                )
        stray = self.line_ids.state_id - self.state_ids
        if stray:
            missing.append(
                self.env._(
                    "%(states)s among the states covered, or no number for it",
                    states=", ".join(stray.mapped("code")),
                )
            )
        return missing

    # Actions

    def action_mark_signed(self):
        self.filtered(lambda r: r.state == "draft").write({"state": "signed"})

    def _check_state(self, allowed, action):
        wrong = self.filtered(lambda r: r.state not in allowed)
        if wrong:
            raise UserError(
                self.env._(
                    "%(name)s is %(state)s and cannot be %(action)s.",
                    name=wrong[0].display_name,
                    state=wrong[0].state,
                    action=action,
                )
            )

    def action_validate(self):
        # Completeness is _check_complete_when_valid's, on the write.
        self._check_state(("draft", "signed"), self.env._("validated"))
        self.write({"state": "valid"})

    def action_revoke(self):
        self._check_state(("valid",), self.env._("revoked"))
        self.write({"state": "revoked"})

    def action_reset_draft(self):
        self._check_state(("signed", "expired", "revoked"), self.env._("reset"))
        self.write({"state": "draft"})

    def action_request_signature(self):
        """Ask the purchaser to sign. Signature integrations override
        ``_request_signature``."""
        for rec in self:
            if not rec._request_signature():
                raise UserError(
                    self.env._(
                        "No signature integration is installed. Attach the "
                        "signed certificate and mark it signed instead."
                    )
                )

    def action_view_moves(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        action["domain"] = [("tax_exemption_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    # Integration hooks

    def _request_signature(self):
        """Start an e-signature request. Return True when one was started."""
        return False

    def _ingest_signed(self, values, document=None, filename=None):
        """Record a certificate the purchaser completed elsewhere.

        The entry point for signature and upload integrations: ``values`` are
        fields read from the signed document, limited to ``_ingest_fields``.
        The result is ``signed``, never ``valid``; a person accepts it.
        """
        self.ensure_one()
        vals = {k: v for k, v in values.items() if k in self._ingest_fields}
        if document:
            vals.update(document=document, document_filename=filename)
        if self.state == "draft":
            vals["state"] = "signed"
        self.write(vals)
        return True

    # Resolution

    def _number_for_state(self, state):
        self.ensure_one()
        line = self.line_ids.filtered(lambda line: line.state_id == state)[:1]
        return line.number or self.number

    def _is_consumed(self, exclude_move=None):
        """A single-purchase certificate is used up by its first posted invoice."""
        self.ensure_one()
        if self.scope != "single":
            return False
        moves = self.move_ids.filtered(
            lambda m: m.state == "posted" and m.move_type != "out_refund"
        )
        if exclude_move:
            moves -= exclude_move
        return bool(moves)

    @api.model
    def _applicable(self, partner, state, date, company=None, exclude_move=None):
        """Every valid certificate exempting ``partner`` in ``state`` on ``date``.

        A certificate of the company, of a parent company (branches inherit),
        or of none applies, as the record rule allows.
        """
        if not partner or not state or not date:
            return self.browse()
        company = company or self.env.company
        candidates = self.search(
            [
                ("partner_id", "=", partner.commercial_partner_id.id),
                ("state", "=", "valid"),
                ("state_ids", "in", state.ids),
                ("effective_date", "<=", date),
                "|",
                ("expiry_date", "=", False),
                ("expiry_date", ">=", date),
                "|",
                ("company_id", "=", False),
                ("company_id", "parent_of", company.id),
            ]
        )
        return candidates.filtered(
            lambda c: not c._is_consumed(exclude_move=exclude_move)
        )

    @api.model
    def _resolve(self, partner, state, date, company=None, exclude_move=None):
        """The certificate to use: blanket before single-purchase, then the
        most recent. Empty when nothing applies."""
        candidates = self._applicable(partner, state, date, company, exclude_move)
        return candidates.sorted(
            lambda c: (c.scope == "blanket", c.effective_date, c.id), reverse=True
        )[:1]

    @api.model
    def _cron_expire(self):
        today = fields.Date.context_today(self)
        expired = self.search(
            [
                ("state", "=", "valid"),
                ("expiry_date", "!=", False),
                ("expiry_date", "<", today),
            ]
        )
        expired.write({"state": "expired"})
        return len(expired)
