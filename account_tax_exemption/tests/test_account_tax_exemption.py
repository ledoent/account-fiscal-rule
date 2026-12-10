# Copyright 2026 Ledo Enterprises
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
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

    def test_per_state_number_satisfies_number(self):
        cert = self._certificate(
            number=False, line_ids=[(0, 0, {"state_id": self.nj.id, "number": "NJ-1"})]
        )
        cert.action_validate()
        self.assertEqual(cert._number_for_state(self.nj), "NJ-1")
        self.assertFalse(cert._number_for_state(self.pa))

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
