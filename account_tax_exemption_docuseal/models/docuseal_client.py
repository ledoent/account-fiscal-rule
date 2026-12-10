# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
import hmac
import logging
import time
from urllib.parse import urljoin, urlparse

import requests

from odoo import models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TIMEOUT = 30
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_REDIRECTS = 3
# DocuSeal signs webhooks "<timestamp>.<hex HMAC-SHA256(secret, '<ts>.<body>')>".
SIGNATURE_TOLERANCE = 5 * 60
PARAM_URL = "account_tax_exemption_docuseal.url"
PARAM_TOKEN = "account_tax_exemption_docuseal.api_token"
PARAM_TEMPLATE = "account_tax_exemption_docuseal.template_id"
PARAM_SECRET = "account_tax_exemption_docuseal.webhook_secret"


class TaxExemptionDocusealClient(models.AbstractModel):
    _name = "account.tax.exemption.docuseal.client"
    _description = "DocuSeal API Client for Tax Exemptions"

    def _param(self, key, required=True):
        value = (self.env["ir.config_parameter"].sudo().get_param(key) or "").strip()
        if required and not value:
            raise UserError(
                self.env._(
                    "DocuSeal is not configured. Set it in Settings > "
                    "Invoicing > Tax Exemptions (DocuSeal)."
                )
            )
        return value

    def _base_url(self):
        return self._param(PARAM_URL).rstrip("/")

    def _request(self, method, path, payload=None):
        url = f"{self._base_url()}/{path.lstrip('/')}"
        try:
            response = requests.request(
                method,
                url,
                headers={
                    "X-Auth-Token": self._param(PARAM_TOKEN),
                    "Accept": "application/json",
                },
                json=payload,
                timeout=TIMEOUT,
                allow_redirects=False,
            )
            response.raise_for_status()
            # An API answer is never a redirect: a 3xx means a wrong URL
            # (http for https, or the wrong host), not success.
            if 300 <= response.status_code < 400:
                raise requests.exceptions.HTTPError(
                    f"unexpected redirect ({response.status_code}) to "
                    f"{response.headers.get('Location')}"
                )
            return response.json() if response.content else {}
        except (requests.exceptions.RequestException, ValueError) as err:
            _logger.warning("DocuSeal %s %s failed: %s", method, path, err)
            raise UserError(
                self.env._("DocuSeal request failed: %(err)s", err=err)
            ) from err

    def create_submission(self, template_id, submitter):
        """Create a one-signer submission. Returns the created submitter."""
        response = self._request(
            "POST",
            "/api/submissions",
            {
                "template_id": int(template_id),
                "send_email": True,
                "submitters": [submitter],
            },
        )
        return response[0] if isinstance(response, list) else response

    def get_submission(self, submission_id):
        return self._request("GET", f"/api/submissions/{int(submission_id)}")

    def archive_submission(self, submission_id):
        """Archive a submission, so its signing link stops working."""
        return self._request("DELETE", f"/api/submissions/{int(submission_id)}")

    def download(self, url):
        """Fetch a document DocuSeal links to, from the DocuSeal host only.

        Redirects are followed by hand so each hop is checked against the
        configured host; ``requests`` would follow them anywhere.
        """
        base = urlparse(self._base_url())
        token = self._param(PARAM_TOKEN)
        for _hop in range(MAX_REDIRECTS + 1):
            target = urlparse(url or "")
            if (target.scheme, target.netloc) != (base.scheme, base.netloc):
                raise UserError(
                    self.env._(
                        "Refusing to download from an unexpected host: %(host)s",
                        host=target.netloc or url,
                    )
                )
            try:
                response = requests.get(
                    url,
                    headers={"X-Auth-Token": token},
                    timeout=TIMEOUT,
                    allow_redirects=False,
                    stream=True,
                )
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("Location", ""))
                    continue
                response.raise_for_status()
                content = b""
                for chunk in response.iter_content(64 * 1024):
                    content += chunk
                    if len(content) > MAX_DOWNLOAD_BYTES:
                        raise UserError(self.env._("DocuSeal document is too large."))
                return content
            except requests.exceptions.RequestException as err:
                _logger.warning("DocuSeal download failed: %s", err)
                raise UserError(
                    self.env._("DocuSeal download failed: %(err)s", err=err)
                ) from err
        raise UserError(self.env._("DocuSeal download redirected too many times."))

    def verify_signature(self, raw_body, header, now=None):
        """True only for a fresh, correctly signed request.

        With no secret configured every request is refused: an unsigned
        webhook would let anyone mark a certificate signed.
        """
        secret = self._param(PARAM_SECRET, required=False)
        if not secret:
            return False
        timestamp, separator, digest = (header or "").strip().partition(".")
        if not separator or not digest or not timestamp.isdigit():
            return False
        now = int(time.time()) if now is None else now
        if abs(now - int(timestamp)) > SIGNATURE_TOLERANCE:
            return False
        expected = hmac.new(
            secret.encode(),
            f"{timestamp}.".encode() + (raw_body or b""),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, digest)
