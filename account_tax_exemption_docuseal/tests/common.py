# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
import hmac

MODULE = "odoo.addons.account_tax_exemption_docuseal.models.docuseal_client"
CLIENT = f"{MODULE}.TaxExemptionDocusealClient"
SECRET = "whsec_test"
BASE = "https://sign.example.com"


def sign(body, ts, secret=SECRET):
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256)
    return f"{ts}.{digest.hexdigest()}"


def configure(env, secret=SECRET):
    params = env["ir.config_parameter"].sudo()
    params.set_param("account_tax_exemption_docuseal.url", BASE)
    params.set_param("account_tax_exemption_docuseal.api_token", "token")
    params.set_param("account_tax_exemption_docuseal.template_id", "7")
    params.set_param("account_tax_exemption_docuseal.webhook_secret", secret or "")


def submission(cert_id, submission_id=42, completed=True, values=None):
    return {
        "id": submission_id,
        "combined_document_url": f"{BASE}/file/signed.pdf",
        "audit_log_url": f"{BASE}/file/audit.pdf",
        "submitters": [
            {
                "external_id": f"account.tax.exemption:{cert_id}",
                "completed_at": "2026-12-10T10:00:00Z" if completed else None,
                "values": values
                if values is not None
                else [
                    {"field": "Permit Number", "value": "12345678"},
                    {"field": "Signer Name", "value": "Pat Buyer"},
                    {"field": "Date Signed", "value": "12/09/2026"},
                ],
            }
        ],
    }
