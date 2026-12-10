1. In DocuSeal, build a template from the state's fillable certificate (for
   example PA REV-1220). Fields the module pre-fills, when the template has
   them: `Purchaser Name`, `Purchaser Street`, `Purchaser City`,
   `Purchaser State`, `Purchaser ZIP`, `Purchaser Email`. Fields it reads
   back: `Permit Number`, `License Number`, `Registration Number` or
   `Exemption Number` (the number), `Signer Name` and `Date Signed`.
2. In DocuSeal, add a webhook to
   `https://<odoo>/account_tax_exemption_docuseal/webhook` for the
   **form.completed** event only, and copy its signing secret.
3. In *Settings > Invoicing > Tax Exemptions (DocuSeal)*, set the DocuSeal
   URL, an API token, the default template id and the webhook secret.
   Every webhook is refused until the secret is set. The URL must be
   DocuSeal's public address (its `HOST`), not an internal service name:
   DocuSeal builds document links on that host, and the module downloads
   only from the configured one.
