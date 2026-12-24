# NexHaat Phase 21 — Marketplace Feature Matrix

Status labels: `COMPLETE`, `PARTIAL`, `BLOCKED`, `NOT IMPLEMENTED`, `NOT APPLICABLE`.

| Domain / Feature | Flask Backend | React Web App | Express Preview Parity | Android Client | Overall Status |
| --- | --- | --- | --- | --- | --- |
| Customer Registration & Login | `app/api/routes/auth.py` | `LoginPage.tsx`, `FlaskAuthPanel.tsx` | `serverMarketplace.ts` (`scrypt` + CSRF) | Retrofit DTOs | PARTIAL (runtime `pytest`/Gradle BLOCKED) |
| Email / Phone OTP & 2FA | `auth.py`, `sms.py`, `two_factor.py` | UI hints only for Flask 2FA | `GET /auth/2fa/status` returns disabled | Code present | BLOCKED (live Brevo/SMS creds missing) |
| Catalog, Categories, Brands & Search | `catalog.py` | `HomePage`, `CatalogPage`, `Search` | `serverMarketplace.ts` | Code present | COMPLETE (code) / BLOCKED (`pytest`/Gradle) |
| Product Variants & Stock | `commerce.py`, `checkout.py` | `ProductDetailPage`, variant utils | `serverMarketplace.ts` | Code present | COMPLETE (Node verified 67/67; `pytest` BLOCKED) |
| Cart & Multi-Vendor Checkout | `commerce.py`, `checkout.py` | `CartPage`, `CheckoutPage` | Single-vendor local parity | Code present | PARTIAL (Express preview is single-vendor in-memory) |
| Promotions / Coupons | `services/promotions.py` | Checkout promo input | `NEXHAAT10` etc. in `serverMarketplace.ts` | Code present | COMPLETE (code) / BLOCKED (`pytest`) |
| Wishlist | `wishlist.py` | `AppContext` + Wishlist UI | User-scoped `wishlistsByScope` | Code present | COMPLETE (code) / BLOCKED (`pytest`) |
| Reviews, Ratings & Helpful Vote | `services/reviews.py` | `ProductDetailPage` | `serverMarketplace.ts` | Code present | COMPLETE (`BE-003` fixed; `pytest` BLOCKED) |
| Orders, Cancel & Timeline | `commerce.py`, `order_timeline.py` | `OrdersPage`, tracking UI | `serverMarketplace.ts` | Code present | COMPLETE (code) / BLOCKED (`pytest`) |
| Returns, Refunds & Settlement | `services/payments.py` | Order return button | Basic return request only | Code present | PARTIAL (live SSLCOMMERZ BLOCKED) |
| Support Tickets (`/api/v1/support/tickets`) | `app/api/routes/support.py`, `app/routes/support.py` | `SupportPage.tsx` | `serverMarketplace.ts` (parity w/ pagination + dedup) | Not wired | COMPLETE (Flask/Express/React; `pytest` BLOCKED) |
| Seller Portal & Moderation | `commerce.py` (`/seller/*`), `routes/seller.py` | `SellerPortalPage.tsx` (contains local/demo state) | Not implemented | Code present | PARTIAL (`INT-001`) |
| Admin Portal | `admin.py` (`/admin/*`), `routes/portals.py` | `AdminPortalPage.tsx` (contains local/demo state) | Not implemented | Not applicable | PARTIAL (`INT-001`) |
| Rider / Delivery Portal | `routes/portals.py` / delivery services | `RiderPortalPage.tsx` (contains local/demo state) | Not implemented | Not applicable | PARTIAL (`INT-001`) |
| Notifications | `notifications.py` | Bell / list UI | `serverMarketplace.ts` | Code present | COMPLETE (code) / BLOCKED (`pytest`) |
| Visual Search & AI Chat | `routes/ai.py`, `app/ai/` | AI panels | `serverAI.ts`, `serverVisualSearch.ts` | Not applicable | BLOCKED (`GEMINI_API_KEY` / AI creds missing) |
| Telegram Bots | `app/telegram/` | N/A | N/A | N/A | BLOCKED (bot tokens/webhooks missing) |
| Multilingual (EN / BN) | Flask-Babel (`en_US`, `bn_BD`) | `t(en, bn)` throughout UI | Localized fields | Resources present | COMPLETE (code) |
