Customer sales-tax exemption certificates, independent of any tax provider.

A certificate records what the purchaser certified (reason, states covered,
number, signer, the signed document) and whether the seller accepted it. It is
held by the commercial entity, never a contact. Only a **Valid** certificate
exempts; a certificate the purchaser completed through a portal or an
e-signature integration arrives as **Signed** and waits for a person.

This module does not change any tax calculation. Whatever computes tax (a tax
provider such as Avalara, a fiscal position, a rate engine) asks
`account.tax.exemption._resolve(partner, state, date, company)` and decides
what the exemption means. Customer invoices record the certificate they were
issued under, with the number for the ship-to state, as a snapshot that later
revocation does not change.

Reasons are seeded with the Streamlined Sales Tax Certificate of Exemption
letters (A to M) plus N, local government; Avalara's entity use codes use the
same letters.
