# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
import logging

from odoo import SUPERUSER_ID, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.account_tax_exemption import EXTERNAL_ID_PREFIX

_logger = logging.getLogger(__name__)


class TaxExemptionDocusealWebhook(http.Controller):
    @http.route(
        "/account_tax_exemption_docuseal/webhook",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def webhook(self, **kwargs):
        raw = request.httprequest.get_data()
        # As OdooBot, not the public user: it authors the chatter and tracking.
        env = request.env(user=SUPERUSER_ID)
        client = env["account.tax.exemption.docuseal.client"]
        header = request.httprequest.headers.get("X-Docuseal-Signature")
        if not client.verify_signature(raw, header):
            return request.make_response("invalid signature", status=401)
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            return request.make_response("bad json", status=400)
        # submission.completed arrives with form.completed for a one-signer
        # template; handling both would race.
        if payload.get("event_type") != "form.completed":
            return request.make_response("ignored", status=200)
        data = payload.get("data") or {}
        submission_id = str(data.get("submission_id") or "")
        if not submission_id.isdigit():
            return request.make_response("ignored", status=200)
        try:
            submission = client.get_submission(submission_id)
        except UserError:
            return request.make_response("docuseal unavailable", status=502)
        cert = self._certificate_for(env, submission, submission_id)
        if not cert:
            _logger.info(
                "DocuSeal submission %s is not a known certificate", submission_id
            )
            return request.make_response("unknown submission", status=200)
        try:
            result = cert._docuseal_complete(submission)
        except UserError as err:
            _logger.warning("DocuSeal completion for %s failed: %s", cert.name, err)
            # DocuSeal retries a non-2xx response.
            return request.make_response("failed", status=502)
        return request.make_response(result, status=200)

    def _certificate_for(self, env, submission, submission_id):
        """The certificate this submission was started for, by both its
        submission id and the external id it was created with."""
        Exemption = env["account.tax.exemption"]
        ids = {
            s.get("external_id")[len(EXTERNAL_ID_PREFIX) :]
            for s in submission.get("submitters") or []
            if str(s.get("external_id") or "").startswith(EXTERNAL_ID_PREFIX)
        }
        ids = [int(i) for i in ids if i.isdigit()]
        if not ids:
            return Exemption
        return Exemption.search(
            [("id", "in", ids), ("docuseal_submission_id", "=", submission_id)],
            limit=1,
        )
