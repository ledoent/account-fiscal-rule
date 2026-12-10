1. Go to *Invoicing > Customers > Tax Exemptions* and create a certificate for
   the customer: reason, states covered (or a group of states), number,
   effective and expiry dates, and the signed document.
2. *Mark Signed* when the purchaser has completed it, then *Validate* once it
   is fully completed. Validation refuses a certificate without a reason, a
   state, or a number when the reason requires one.
3. A customer invoice for that customer, shipped to a covered state and dated
   inside the certificate's validity, shows the certificate under *Other Info*.
4. A daily job moves certificates past their expiry date to *Expired*.

For integrators: override `_request_signature` to start an e-signature
request, and call `_ingest_signed(values, document, filename)` when a signed
certificate comes back. Inherit `account.tax.exemption.mixin` to record the
exemption on another document type.
