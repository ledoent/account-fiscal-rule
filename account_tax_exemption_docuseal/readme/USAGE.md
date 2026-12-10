On a draft certificate, *Request Signature* creates a DocuSeal submission
pre-filled from the customer and DocuSeal emails the customer a signing link.
When they finish, the webhook re-reads the submission from the DocuSeal API
(it never trusts the webhook body), downloads the signed PDF and audit log
from the DocuSeal host only, fills in the number, signer and date, and marks
the certificate **Signed**. Review it and *Validate*.
