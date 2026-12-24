# CONTRIBUTING — NexHaat

**Original Author / Licensor:** Shajeduzzaman Enan  
**Repository:** `shajeduzzamanenan992008inc/NexHaat`  
**Active License:** See the root [LICENSE](LICENSE) (proprietary draft notice)

## Contribution policy

Contributions are welcome for this repository. A pull request is not automatically accepted and does not itself transfer copyright. Before submitting, confirm that you own the contribution or have authority to submit it. Contributors retain ownership of their original work. Any commercial use, redistribution, or relicensing requires separate explicit written consent from the Original Author or a Contributor License Agreement that expressly grants those rights.

## Required practices

1. Never include secrets, customer data, production database dumps, signing keys, Android keystores, API tokens, Brevo/SSLCOMMERZ credentials, Telegram bot tokens, passwords, or private `.env` / `local.properties` values.
2. Describe changes, security impact, financial/payment/order-state impact, database migration impact, and tests performed (for Flask, React/Node, or Android as applicable).
3. Follow existing architecture, formatting (Ruff, TypeScript, `.editorconfig`), modular-monolith boundaries, server-authoritative commerce rules, test, and security guidance.
4. Changes affecting authentication, 2FA/OTP challenges, CSRF/session handling, role-based access control (Customer/Seller/Rider/Admin), checkout/pricing/decimal arithmetic, SSLCOMMERZ payment callbacks/IPN, seller settlements, product media quarantine/scanning pipelines, AI Core tool registries/guardrails, Telegram webhook allowlists, database migrations, CI workflows, and release builds require maintainer review.
5. Preserve copyright, attribution, third-party notices, and license requirements.
6. Do not submit third-party code or assets without confirming permission and required notices.

See the root [LICENSE](LICENSE) and [AGENTS.md](AGENTS.md). The license applies only to licensable first-party materials in this repository; other projects and third-party materials are excluded.