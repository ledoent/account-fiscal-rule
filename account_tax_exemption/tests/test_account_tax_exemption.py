# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAccountTaxExemption(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Exemption = cls.env["account.tax.exemption"]
        us = cls.env.ref("base.us")
        cls.pa = cls.env.ref("base.state_us_39")
        cls.nj = cls.env.ref("base.state_us_25")
        cls.oh = cls.env.ref("base.state_us_30")
        cls.resale = cls.env.ref("account_tax_exemption.reason_g")
        cls.government = cls.env.ref("account_tax_exemption.reason_n")
        cls.company_partner = cls.env["res.partner"].create(
            {
                "name": "Reseller Inc",
                "is_company": True,
                "country_id": us.id,
                "state_id": cls.pa.id,
            }
        )
        cls.contact = cls.env["res.partner"].create(
            {"name": "Buyer", "parent_id": cls.company_partner.id, "type": "contact"}
        )
        cls.today = fields.Date.today()

    def _certificate(self, **vals):
        values = {
            "partner_id": self.company_partner.id,
            "reason_id": self.resale.id,
            "number": "12345678",
            "state_ids": [(6, 0, [self.pa.id, self.nj.id])],
            "effective_date": self.today - timedelta(days=10),
        }
        values.update(vals)
        return self.Exemption.create(values)

    def test_contact_is_replaced_by_commercial_partner(self):
        cert = self._certificate(partner_id=self.contact.id)
        self.assertEqual(cert.partner_id, self.company_partner)
        cert.write({"partner_id": self.contact.id})
        self.assertEqual(cert.partner_id, self.company_partner)

    def test_validate_requires_fully_completed(self):
        cert = self._certificate(number=False)
        with self.assertRaises(UserError):
            cert.action_validate()
        cert.reason_id = self.government
        cert.action_validate()
        self.assertEqual(cert.state, "valid")
        with self.assertRaises(ValidationError):
            cert.write({"state_ids": [(5, 0, 0)]})

    def test_per_state_numbers_must_cover_every_state(self):
        cert = self._certificate(
            number=False, line_ids=[(0, 0, {"state_id": self.nj.id, "number": "NJ-1"})]
        )
        # PA is covered but has no number.
        with self.assertRaises(UserError) as raised:
            cert.action_validate()
        self.assertIn("PA", str(raised.exception))
        cert.line_ids = [(0, 0, {"state_id": self.pa.id, "number": "PA-1"})]
        cert.action_validate()
        self.assertEqual(cert._number_for_state(self.nj), "NJ-1")
        self.assertEqual(cert._number_for_state(self.pa), "PA-1")
        # Deleting a line directly cannot leave a valid certificate incomplete.
        with self.assertRaises(ValidationError):
            cert.line_ids.filtered(lambda line: line.state_id == self.pa).unlink()

    def test_dates(self):
        with self.assertRaises(ValidationError):
            self._certificate(expiry_date=self.today - timedelta(days=20))

    def test_resolve_only_valid_covering_and_current(self):
        cert = self._certificate()
        resolve = self.Exemption._resolve
        self.assertFalse(resolve(self.contact, self.pa, self.today))
        cert.action_mark_signed()
        self.assertEqual(cert.state, "signed")
        self.assertFalse(resolve(self.contact, self.pa, self.today))
        cert.action_validate()
        self.assertEqual(resolve(self.contact, self.pa, self.today), cert)
        self.assertFalse(resolve(self.contact, self.oh, self.today))
        self.assertFalse(
            resolve(self.contact, self.pa, self.today - timedelta(days=30))
        )
        cert.expiry_date = self.today - timedelta(days=1)
        self.assertFalse(resolve(self.contact, self.pa, self.today))
        cert.expiry_date = False
        cert.action_revoke()
        self.assertFalse(resolve(self.contact, self.pa, self.today))

    def test_resolve_respects_company(self):
        other = self.setup_other_company()["company"]
        cert = self._certificate(company_id=other.id)
        cert.action_validate()
        self.assertFalse(self.Exemption._resolve(self.contact, self.pa, self.today))
        cert.company_id = False
        self.assertEqual(
            self.Exemption._resolve(self.contact, self.pa, self.today), cert
        )

    def test_blanket_preferred_over_single(self):
        single = self._certificate(scope="single", effective_date=self.today)
        blanket = self._certificate()
        (single | blanket).action_validate()
        self.assertEqual(
            self.Exemption._resolve(self.contact, self.pa, self.today), blanket
        )

    def test_invoice_snapshot_and_single_use(self):
        cert = self._certificate(scope="single")
        cert.action_validate()
        invoice = self.init_invoice(
            "out_invoice",
            partner=self.contact,
            invoice_date=self.today,
            products=self.product_a,
        )
        self.assertEqual(invoice.tax_exemption_id, cert)
        self.assertEqual(invoice.tax_exemption_number, "12345678")
        invoice.action_post()
        self.assertEqual(cert.move_count, 1)
        # Posted: the exemption it was issued under stays put.
        cert.action_revoke()
        self.assertEqual(invoice.tax_exemption_id, cert)
        # A used single-purchase certificate exempts nothing else.
        cert.action_reset_draft()
        cert.action_validate()
        second = self.init_invoice(
            "out_invoice",
            partner=self.contact,
            invoice_date=self.today,
            products=self.product_a,
        )
        self.assertFalse(second.tax_exemption_id)

    def test_vendor_bill_never_exempt(self):
        self._certificate().action_validate()
        bill = self.init_invoice(
            "in_invoice",
            partner=self.contact,
            invoice_date=self.today,
            products=self.product_a,
        )
        self.assertFalse(bill.tax_exemption_id)

    def test_request_signature_without_integration(self):
        with self.assertRaises(UserError):
            self._certificate().action_request_signature()

    def test_ingest_signed_never_validates(self):
        cert = self._certificate(number=False)
        cert._ingest_signed(
            {"number": "999", "signer_name": "Pat"},
            document=BinaryBytes(b"%PDF-1.7"),
            filename="c.pdf",
        )
        self.assertEqual(cert.state, "signed")
        self.assertEqual(cert.number, "999")
        self.assertEqual(cert.document_filename, "c.pdf")

    def test_cron_expire(self):
        cert = self._certificate(expiry_date=self.today + timedelta(days=1))
        cert.action_validate()
        cert.expiry_date = self.today - timedelta(days=1)
        self.assertEqual(self.Exemption._cron_expire(), 1)
        self.assertEqual(cert.state, "expired")

    def test_partner_count_from_contact(self):
        self._certificate()
        self.assertEqual(self.contact.tax_exemption_count, 1)
        action = self.contact.action_view_tax_exemptions()
        self.assertEqual(
            action["domain"], [("partner_id", "=", self.company_partner.id)]
        )

    def _invoice(self, partner=None, invoice_date=None, **kwargs):
        return self.init_invoice(
            "out_invoice",
            partner=partner or self.contact,
            invoice_date=invoice_date or self.today,
            products=self.product_a,
            **kwargs,
        )

    def test_single_use_cannot_post_twice(self):
        cert = self._certificate(scope="single")
        cert.action_validate()
        first, second = self._invoice(), self._invoice()
        self.assertEqual(first.tax_exemption_id, cert)
        self.assertEqual(second.tax_exemption_id, cert)
        first.action_post()
        with self.assertRaises(UserError) as raised:
            second.action_post()
        self.assertIn("already be used", str(raised.exception))

    def test_post_refuses_a_revoked_certificate(self):
        cert = self._certificate()
        cert.action_validate()
        invoice = self._invoice()
        cert.action_revoke()
        self.assertEqual(invoice.tax_exemption_id, cert)
        with self.assertRaises(UserError):
            invoice.action_post()

    def test_post_checks_the_date_posting_sets(self):
        cert = self._certificate()
        cert.action_validate()
        invoice = self._invoice()
        invoice.invoice_date = False
        self.assertEqual(invoice.tax_exemption_id, cert)
        # Expired before the invoice date that posting will give it (today).
        cert.expiry_date = self.today - timedelta(days=1)
        with self.assertRaises(UserError):
            invoice.action_post()

    def test_post_refuses_a_certificate_for_another_state(self):
        cert = self._certificate(state_ids=[(6, 0, [self.nj.id])])
        cert.action_validate()
        invoice = self._invoice()
        self.assertFalse(invoice.tax_exemption_id)
        invoice.tax_exemption_id = cert
        with self.assertRaises(UserError):
            invoice.action_post()

    def test_posted_snapshot_is_frozen(self):
        cert = self._certificate()
        cert.action_validate()
        invoice = self._invoice()
        invoice.action_post()
        with self.assertRaises(UserError):
            invoice.tax_exemption_number = "OTHER"
        with self.assertRaises(UserError):
            invoice.tax_exemption_id = False

    def test_credit_note_keeps_the_invoice_exemption(self):
        cert = self._certificate(scope="single")
        cert.action_validate()
        invoice = self._invoice()
        invoice.action_post()
        refund = invoice._reverse_moves()
        self.assertEqual(refund.tax_exemption_id, cert)
        self.assertEqual(refund.tax_exemption_number, "12345678")
        refund.action_post()
        self.assertEqual(refund.state, "posted")

    def test_invoice_takes_the_ship_to_state_number(self):
        cert = self._certificate(
            line_ids=[(0, 0, {"state_id": self.nj.id, "number": "NJ-1"})]
        )
        cert.action_validate()
        delivery = self.env["res.partner"].create(
            {
                "name": "NJ warehouse",
                "parent_id": self.company_partner.id,
                "type": "delivery",
                "state_id": self.nj.id,
            }
        )
        invoice = self._invoice()
        invoice.partner_shipping_id = delivery
        self.assertEqual(invoice.tax_exemption_id, cert)
        self.assertEqual(invoice.tax_exemption_number, "NJ-1")

    def test_only_a_manager_validates(self):
        clerk = new_test_user(
            self.env,
            login="exemption-clerk",
            groups="base.group_user,account.group_account_invoice",
            company_id=self.env.company.id,
            company_ids=[(6, 0, self.env.company.ids)],
        )
        cert = self._certificate().with_user(clerk)
        cert.action_mark_signed()
        with self.assertRaises(AccessError):
            cert.action_validate()
        with self.assertRaises(AccessError):
            self.Exemption.with_user(clerk).create(
                {
                    "partner_id": self.company_partner.id,
                    "reason_id": self.government.id,
                    "state_ids": [(6, 0, [self.pa.id])],
                    "state": "valid",
                }
            )

    def test_plain_user_cannot_read_certificates(self):
        employee = new_test_user(
            self.env,
            login="exemption-employee",
            groups="base.group_user",
            company_id=self.env.company.id,
            company_ids=[(6, 0, self.env.company.ids)],
        )
        cert = self._certificate()
        with self.assertRaises(AccessError):
            cert.with_user(employee).read(["number"])

    def test_state_transitions_are_guarded(self):
        cert = self._certificate()
        cert.action_validate()
        cert.action_revoke()
        with self.assertRaises(UserError):
            cert.action_validate()
        with self.assertRaises(UserError):
            cert.action_revoke()

    def test_ingest_signed_writes_only_document_fields(self):
        cert = self._certificate()
        cert.action_mark_signed()
        other = self.env["res.partner"].create({"name": "Someone Else"})
        cert._ingest_signed(
            {"state": "valid", "partner_id": other.id, "scope": "single", "number": "1"}
        )
        self.assertEqual(cert.state, "signed")
        self.assertEqual(cert.partner_id, self.company_partner)
        self.assertEqual(cert.scope, "blanket")
        self.assertEqual(cert.number, "1")

    def test_branch_uses_its_parent_company_certificate(self):
        branch = self.env["res.company"].create(
            {"name": "Exemption Branch", "parent_id": self.env.company.id}
        )
        cert = self._certificate(company_id=self.env.company.id)
        cert.action_validate()
        self.assertEqual(
            self.Exemption._resolve(self.contact, self.pa, self.today, company=branch),
            cert,
        )
