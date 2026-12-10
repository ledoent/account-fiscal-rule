# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re
from datetime import datetime, timezone

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from .docuseal_client import PARAM_TEMPLATE

# Template field names. Pre-filled on the way out; read back on completion.
# A field the template lacks is skipped.
PREFILL_FIELDS = (
    "Purchaser Name",
    "Purchaser Street",
    "Purchaser City",
    "Purchaser State",
    "Purchaser ZIP",
    "Purchaser Email",
)
READ_BACK = {
    "Permit Number": "number",
    "License Number": "number",
    "Registration Number": "number",
    "Exemption Number": "number",
    "Signer Name": "signer_name",
    "Date Signed": "signed_date",
}
EXTERNAL_ID_PREFIX = "account.tax.exemption:"


class AccountTaxExemption(models.Model):
    _inherit = "account.tax.exemption"

    docuseal_template_id = fields.Char(
        string="DocuSeal Template",
        help="Template id for this certificate. Empty uses the default.",
    )
    docuseal_submission_id = fields.Char(readonly=True, copy=False, index=True)
    docuseal_sign_url = fields.Char(string="Signing Page", readonly=True, copy=False)

    def _docuseal_template(self):
        self.ensure_one()
        template = self.docuseal_template_id or (
            self.env["ir.config_parameter"].sudo().get_str(PARAM_TEMPLATE)
        )
        if not template or not str(template).strip().isdigit():
            raise UserError(
                self.env._("No DocuSeal template is set for %(name)s.", name=self.name)
            )
        return template

    def _docuseal_submitter(self):
        self.ensure_one()
        partner = self.partner_id
        email = partner.email
        if not email:
            raise UserError(
                self.env._(
                    "%(partner)s has no email to send the certificate to.",
                    partner=partner.display_name,
                )
            )
        prefill = dict(
            zip(
                PREFILL_FIELDS,
                (
                    partner.name,
                    " ".join(filter(None, [partner.street, partner.street2])),
                    partner.city,
                    partner.state_id.code,
                    partner.zip,
                    email,
                ),
                strict=True,
            )
        )
        return {
            "email": email,
            "name": partner.name,
            "external_id": f"{EXTERNAL_ID_PREFIX}{self.id}",
            "fields": [
                {"name": name, "default_value": value}
                for name, value in prefill.items()
                if value
            ],
        }

    def _request_signature(self):
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._("Only a draft certificate can be sent."))
        client = self.env["account.tax.exemption.docuseal.client"]
        submitter = client.create_submission(
            self._docuseal_template(), self._docuseal_submitter()
        )
        slug = submitter.get("slug")
        self.write(
            {
                "docuseal_submission_id": str(submitter.get("submission_id") or ""),
                "docuseal_sign_url": slug and f"{client._base_url()}/s/{slug}",
            }
        )
        self.message_post(body=self.env._("Sent to the purchaser to sign in DocuSeal."))
        return True

    def action_open_docuseal(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": self.docuseal_sign_url,
            "target": "new",
        }

    def _docuseal_complete(self, submission):
        """File a completed submission, re-read from the API, never the webhook.

        Returns ``stored``, ``already`` or ``incomplete``.
        """
        self.ensure_one()
        if self.state != "draft":
            return "already"
        submitters = submission.get("submitters") or []
        done = [s for s in submitters if s.get("completed_at")]
        if not done:
            return "incomplete"
        client = self.env["account.tax.exemption.docuseal.client"]
        url = submission.get("combined_document_url") or (
            (submission.get("documents") or [{}])[0].get("url")
        )
        if not url:
            raise UserError(self.env._("The submission has no signed document."))
        document = client.download(url)
        values = self._docuseal_read_back(done[0].get("values") or [])
        self._ingest_signed(
            values,
            document=BinaryBytes(document),
            filename=f"{self.name or 'certificate'}.pdf",
        )
        attachments = []
        if submission.get("audit_log_url"):
            attachments.append(
                ("audit-log.pdf", client.download(submission["audit_log_url"]))
            )
        self.message_post(
            body=self.env._("Signed in DocuSeal; waiting for review."),
            attachments=attachments,
        )
        return "stored"

    def _docuseal_read_back(self, values):
        out = {}
        for item in values:
            target = READ_BACK.get(item.get("field"))
            value = item.get("value")
            if not target or target in out or value in (None, "", []):
                continue
            if target == "signed_date":
                value = self._docuseal_date(value)
                if not value:
                    continue
            out[target] = str(value)
        return out

    @staticmethod
    def _docuseal_date(value):
        text = str(value).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return text
        for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S.%fZ"):
            try:
                parsed = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
                return parsed.date().isoformat()
            except ValueError:
                continue
        return False
