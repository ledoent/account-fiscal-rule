# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import time
from unittest import mock

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from .common import BASE, CLIENT, MODULE, configure, sign, submission


def _response(status=200, content=b"%PDF-1.7", location=None):
    resp = mock.Mock()
    resp.status_code = status
    resp.is_redirect = location is not None
    resp.headers = {"Location": location} if location else {}
    resp.iter_content.return_value = [content]
    resp.raise_for_status.return_value = None
    return resp


@tagged("post_install", "-at_install")
class TestDocusealClient(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        configure(cls.env)
        cls.client = cls.env["account.tax.exemption.docuseal.client"]
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Reseller Inc",
                "is_company": True,
                "email": "buyer@example.com",
                "street": "1 Main St",
                "city": "Blairsville",
                "zip": "15717",
                "state_id": cls.env.ref("base.state_us_39").id,
                "country_id": cls.env.ref("base.us").id,
            }
        )
        cls.cert = cls.env["account.tax.exemption"].create(
            {
                "partner_id": cls.partner.id,
                "reason_id": cls.env.ref("account_tax_exemption.reason_g").id,
                "state_ids": [(6, 0, cls.env.ref("base.state_us_39").ids)],
            }
        )

    def test_signature(self):
        body = b'{"event_type":"form.completed"}'
        now = int(time.time())
        self.assertTrue(self.client.verify_signature(body, sign(body, now)))
        self.assertFalse(self.client.verify_signature(body, sign(body, now - 600)))
        self.assertFalse(self.client.verify_signature(body + b" ", sign(body, now)))
        self.assertFalse(self.client.verify_signature(body, sign(body, now, "other")))
        for bad in (None, "", "abc", f"{now}.", ".deadbeef"):
            self.assertFalse(self.client.verify_signature(body, bad))

    def test_no_secret_refuses_everything(self):
        configure(self.env, secret=None)
        body = b"{}"
        ts = int(time.time())
        self.assertFalse(self.client.verify_signature(body, sign(body, ts)))

    def test_download_only_from_docuseal(self):
        with mock.patch(f"{MODULE}.requests.get") as get:
            with self.assertRaises(UserError):
                self.client.download("https://evil.example.com/x.pdf")
            with self.assertRaises(UserError):
                self.client.download("http://sign.example.com/x.pdf")
            get.assert_not_called()

    def test_download_checks_every_redirect(self):
        with mock.patch(f"{MODULE}.requests.get") as get:
            get.side_effect = [
                _response(302, location="/file/real.pdf"),
                _response(200, b"%PDF-ok"),
            ]
            self.assertEqual(self.client.download(f"{BASE}/file/x"), b"%PDF-ok")
            self.assertEqual(get.call_args[0][0], f"{BASE}/file/real.pdf")
            get.side_effect = [_response(302, location="https://169.254.169.254/")]
            with self.assertRaises(UserError):
                self.client.download(f"{BASE}/file/x")

    def test_download_size_cap(self):
        with (
            mock.patch(f"{MODULE}.requests.get", return_value=_response()),
            mock.patch(f"{MODULE}.MAX_DOWNLOAD_BYTES", 4),
        ):
            with self.assertRaises(UserError):
                self.client.download(f"{BASE}/file/x")

    def test_request_signature(self):
        created = {"submission_id": 42, "slug": "AbC"}
        with mock.patch(f"{CLIENT}.create_submission", return_value=created) as create:
            self.cert.action_request_signature()
        template, submitter = create.call_args[0]
        self.assertEqual(template, "7")
        self.assertEqual(
            submitter["external_id"], f"account.tax.exemption:{self.cert.id}"
        )
        prefill = {f["name"]: f["default_value"] for f in submitter["fields"]}
        self.assertEqual(prefill["Purchaser State"], "PA")
        self.assertEqual(prefill["Purchaser ZIP"], "15717")
        self.assertEqual(self.cert.docuseal_submission_id, "42")
        self.assertEqual(self.cert.docuseal_sign_url, f"{BASE}/s/AbC")
        self.assertEqual(self.cert.state, "draft")

    def test_request_signature_needs_email_and_draft(self):
        self.partner.email = False
        with self.assertRaises(UserError):
            self.cert._request_signature()
        self.partner.email = "buyer@example.com"
        self.cert.action_mark_signed()
        with self.assertRaises(UserError):
            self.cert._request_signature()

    def test_complete_files_document_and_reads_back(self):
        self.cert.docuseal_submission_id = "42"
        with mock.patch(f"{CLIENT}.download", return_value=b"%PDF-1.7"):
            result = self.cert._docuseal_complete(submission(self.cert.id))
            self.assertEqual(result, "stored")
            self.assertEqual(self.cert.state, "signed")
            self.assertEqual(self.cert.number, "12345678")
            self.assertEqual(self.cert.signer_name, "Pat Buyer")
            self.assertEqual(str(self.cert.signed_date), "2026-12-09")
            self.assertTrue(self.cert.document)
            # A repeated webhook changes nothing.
            again = self.cert._docuseal_complete(submission(self.cert.id))
            self.assertEqual(again, "already")

    def test_complete_waits_for_the_signer(self):
        result = self.cert._docuseal_complete(submission(self.cert.id, completed=False))
        self.assertEqual(result, "incomplete")
        self.assertEqual(self.cert.state, "draft")

    def test_request_refuses_redirects_and_non_json(self):
        redirect = mock.Mock(status_code=301, content=b"", headers={"Location": BASE})
        html = mock.Mock(status_code=200, content=b"<html>")
        html.json.side_effect = ValueError("not json")
        for resp in (redirect, html):
            resp.raise_for_status.return_value = None
            with (
                mock.patch(f"{MODULE}.requests.request", return_value=resp),
                self.assertRaises(UserError),
            ):
                self.client.get_submission(42)

    def test_request_again_archives_the_earlier_submission(self):
        self.cert.docuseal_submission_id = "41"
        with (
            mock.patch(f"{CLIENT}.archive_submission") as archive,
            mock.patch(
                f"{CLIENT}.create_submission",
                return_value={"submission_id": 42, "slug": "New"},
            ),
        ):
            self.cert.action_request_signature()
        archive.assert_called_once_with("41")
        self.assertEqual(self.cert.docuseal_submission_id, "42")
        # One DocuSeal no longer has does not block a fresh request.
        with (
            mock.patch(f"{CLIENT}.archive_submission", side_effect=UserError("404")),
            mock.patch(
                f"{CLIENT}.create_submission",
                return_value={"submission_id": 43, "slug": "Newer"},
            ),
        ):
            self.cert.action_request_signature()
        self.assertEqual(self.cert.docuseal_submission_id, "43")

    def test_request_needs_a_submission_back(self):
        with (
            mock.patch(f"{CLIENT}.create_submission", return_value={}),
            self.assertRaises(UserError),
        ):
            self.cert.action_request_signature()
        self.assertFalse(self.cert.docuseal_submission_id)

    def test_marked_signed_still_gets_the_document(self):
        self.cert.docuseal_submission_id = "42"
        self.cert.action_mark_signed()
        with mock.patch(f"{CLIENT}.download", return_value=b"%PDF-1.7"):
            self.assertEqual(
                self.cert._docuseal_complete(submission(self.cert.id)), "stored"
            )
            self.assertTrue(self.cert.document)
            self.assertEqual(
                self.cert._docuseal_complete(submission(self.cert.id)), "already"
            )

    def test_reset_forgets_the_submission(self):
        self.cert.write(
            {"docuseal_submission_id": "42", "docuseal_sign_url": f"{BASE}/s/x"}
        )
        self.cert.action_mark_signed()
        self.cert.action_reset_draft()
        self.assertFalse(self.cert.docuseal_submission_id)
        self.assertFalse(self.cert.docuseal_sign_url)

    def test_complete_falls_back_to_the_first_document(self):
        sub = submission(self.cert.id)
        del sub["combined_document_url"], sub["audit_log_url"]
        sub["documents"] = [{"url": f"{BASE}/file/doc.pdf"}]
        with mock.patch(f"{CLIENT}.download", return_value=b"%PDF-1.7") as download:
            self.assertEqual(self.cert._docuseal_complete(sub), "stored")
        download.assert_called_once_with(f"{BASE}/file/doc.pdf")

    def test_complete_without_a_document_fails(self):
        sub = submission(self.cert.id)
        del sub["combined_document_url"]
        with (
            mock.patch(f"{CLIENT}.download") as download,
            self.assertRaises(UserError),
        ):
            self.cert._docuseal_complete(sub)
        download.assert_not_called()
        self.assertEqual(self.cert.state, "draft")

    def test_docuseal_date(self):
        for raw in (
            "2026-12-09",
            "12/09/2026",
            "2026-12-09T10:00:00Z",
            "2026-12-09T10:00:00.123Z",
            "2026-12-09T10:00:00+00:00",
        ):
            self.assertEqual(self.cert._docuseal_date(raw), "2026-12-09", raw)
        self.assertFalse(self.cert._docuseal_date("next week"))
