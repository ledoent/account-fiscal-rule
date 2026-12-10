# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import json
import time
from unittest import mock

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from .common import CLIENT, configure, sign, submission

URL = "/account_tax_exemption_docuseal/webhook"


@tagged("post_install", "-at_install")
class TestWebhook(HttpCase):
    def setUp(self):
        super().setUp()
        configure(self.env)
        partner = self.env["res.partner"].create(
            {"name": "Reseller Inc", "is_company": True, "email": "b@example.com"}
        )
        self.cert = self.env["account.tax.exemption"].create(
            {"partner_id": partner.id, "docuseal_submission_id": "42"}
        )
        self.env.flush_all()

    def _post(self, payload, signed=True, secret=None):
        body = json.dumps(payload).encode()
        headers = {"Content-Type": "application/json"}
        if signed:
            ts = int(time.time())
            headers["X-Docuseal-Signature"] = (
                sign(body, ts, secret) if secret else sign(body, ts)
            )
        return self.url_open(URL, data=body, headers=headers)

    def _completed(self, submission_id=42):
        return {
            "event_type": "form.completed",
            "data": {"submission_id": submission_id},
        }

    def test_unsigned_and_forged_are_refused(self):
        self.assertEqual(self._post(self._completed(), signed=False).status_code, 401)
        forged = self._post(self._completed(), secret="guess")
        self.assertEqual(forged.status_code, 401)

    def test_refused_when_no_secret_is_set(self):
        configure(self.env, secret=None)
        self.env.flush_all()
        self.assertEqual(
            self._post(self._completed(), secret="anything").status_code, 401
        )

    def test_completed_is_filed_from_the_api(self):
        with (
            mock.patch(
                f"{CLIENT}.get_submission", return_value=submission(self.cert.id)
            ) as get,
            mock.patch(f"{CLIENT}.download", return_value=b"%PDF-1.7"),
        ):
            resp = self._post(self._completed())
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.text, "stored")
        get.assert_called_once_with("42")
        self.cert.invalidate_recordset()
        self.assertEqual(self.cert.state, "signed")
        self.assertEqual(self.cert.number, "12345678")
        # Written as OdooBot, not the public user the route runs as.
        authors = self.cert.message_ids.author_id
        self.assertIn(self.env.ref("base.partner_root"), authors)
        self.assertNotIn(self.env.ref("base.public_partner"), authors)

    def test_submission_completed_is_ignored(self):
        payload = {"event_type": "submission.completed", "data": {"id": 42}}
        with mock.patch(f"{CLIENT}.get_submission") as get:
            self.assertEqual(self._post(payload).text, "ignored")
            get.assert_not_called()

    def test_submission_for_another_certificate(self):
        other = submission(self.cert.id + 1000)
        with mock.patch(f"{CLIENT}.get_submission", return_value=other):
            self.assertEqual(self._post(self._completed()).text, "unknown submission")
        self.cert.invalidate_recordset()
        self.assertEqual(self.cert.state, "draft")

    def test_docuseal_down_asks_for_a_retry(self):
        with mock.patch(f"{CLIENT}.get_submission", side_effect=UserError("down")):
            self.assertEqual(self._post(self._completed()).status_code, 502)

    def test_bad_json_and_bad_ids(self):
        body = b"not json"
        headers = {
            "Content-Type": "application/json",
            "X-Docuseal-Signature": sign(body, int(time.time())),
        }
        self.assertEqual(
            self.url_open(URL, data=body, headers=headers).status_code, 400
        )
        with mock.patch(f"{CLIENT}.get_submission") as get:
            for submission_id in ("42abc", "", None, "../1"):
                resp = self._post(self._completed(submission_id))
                self.assertEqual(resp.text, "ignored")
            get.assert_not_called()

    def test_replay_after_reset_matches_nothing(self):
        self.cert.action_mark_signed()
        self.cert.action_reset_draft()
        self.env.flush_all()
        with (
            mock.patch(
                f"{CLIENT}.get_submission", return_value=submission(self.cert.id)
            ),
            mock.patch(f"{CLIENT}.download") as download,
        ):
            self.assertEqual(self._post(self._completed()).text, "unknown submission")
        download.assert_not_called()
