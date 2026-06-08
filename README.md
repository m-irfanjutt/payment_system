# Django Stripe Payment System

Reusable Django REST Framework payment service for Stripe. It is designed so one payment server can support more than one app, tenant, project, or product at the same time.

Every API response follows the same shape:

```json
{
  "status": true,
  "status_code": 200,
  "message": "Human readable message",
  "data": {}
}
```

## What This Server Handles

- Multi-app payment ownership through `Project`.
- Per-project users through `ProjectUser`.
- Linking payments to records in other apps through `LinkedObject`.
- Stripe Customer creation and syncing.
- Payment method CRUD-like operations.
- Default payment method management.
- SetupIntents for saving cards/bank payment methods.
- Checkout Sessions for hosted payment, setup, and subscription flows.
- Direct PaymentIntents for custom payment flows.
- Invoice creation and invoice actions.
- Stripe Financial Connections for bank account linking.
- Refund creation.
- Stripe webhook receiving and local state syncing.
- Optional API-key protection for production.
- Separate test settings for automated tests.

## Project Structure

```text
payment_system/
  config/
    settings.py          # Main settings, env-driven
    test_settings.py     # Test settings with in-memory DB
    urls.py              # Root URL routing
    wsgi.py              # WSGI entrypoint
    asgi.py              # ASGI entrypoint
  payments/
    models.py            # Project, ProjectUser, Stripe record mirrors
    serializers.py       # Request/response validation
    views.py             # APIView endpoints
    urls.py              # Payment API routes
    stripe_service.py    # Stripe client helpers and error mapping
    responses.py         # Generic response envelope helpers
    exceptions.py        # Global DRF exception handler
    permissions.py       # Optional API-key permission
    admin.py             # Django admin registration
  manage.py
  requirements.txt
  .env.example
```

## Requirements

- Python 3.10+
- pip
- Stripe account
- Stripe API secret key
- Stripe webhook secret for production/staging webhooks

The current workspace Python does not include `pip`, so install `python3-pip` or use a Python distribution/virtualenv that includes pip before running the setup commands.

## Local Setup

From the project directory:

```bash
cd /home/moazam/projects/payment_system
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API will be available at:

```text
http://127.0.0.1:8000/api/payments/
```

The Django admin will be available at:

```text
http://127.0.0.1:8000/admin/
```

## Environment Variables

Copy `.env.example` to `.env` and update values.

```env
DEBUG=True
SECRET_KEY=change-me
ALLOWED_HOSTS=localhost,127.0.0.1
PAYMENT_API_KEYS=
CSRF_TRUSTED_ORIGINS=
SECURE_SSL_REDIRECT=False
SESSION_COOKIE_SECURE=False
CSRF_COOKIE_SECURE=False
USE_X_FORWARDED_PROTO=False
STRIPE_SECRET_KEY=sk_test_change_me
STRIPE_WEBHOOK_SECRET=whsec_change_me
STRIPE_API_VERSION=
FRONTEND_SUCCESS_URL=http://localhost:3000/payment/success?session_id={CHECKOUT_SESSION_ID}
FRONTEND_CANCEL_URL=http://localhost:3000/payment/cancel
```

### Important Variables

| Variable | Required | Description |
| --- | --- | --- |
| `DEBUG` | Yes | Use `True` locally, `False` in production. |
| `SECRET_KEY` | Yes | Django secret key. Must be strong when `DEBUG=False`. |
| `ALLOWED_HOSTS` | Yes | Comma-separated hosts allowed to serve this app. |
| `PAYMENT_API_KEYS` | Production recommended | Comma-separated internal API keys. If empty, endpoints are open. |
| `STRIPE_SECRET_KEY` | Yes for Stripe APIs | Stripe secret key, usually `sk_test_...` locally and `sk_live_...` in production. |
| `STRIPE_WEBHOOK_SECRET` | Strongly recommended | Stripe webhook signing secret, usually `whsec_...`. |
| `STRIPE_API_VERSION` | Optional | Leave blank to use Stripe account default. Pin only after staging tests. |
| `FRONTEND_SUCCESS_URL` | Yes for Checkout | URL Stripe redirects to after successful Checkout. |
| `FRONTEND_CANCEL_URL` | Yes for Checkout | URL Stripe redirects to after cancelled Checkout. |
| `CSRF_TRUSTED_ORIGINS` | Production if browser/admin needed | Comma-separated trusted origins like `https://payments.example.com`. |
| `SECURE_SSL_REDIRECT` | Production | Redirect HTTP to HTTPS. Usually handled by proxy, but can be enabled here. |
| `SESSION_COOKIE_SECURE` | Production | Set `True` for HTTPS-only session cookies. |
| `CSRF_COOKIE_SECURE` | Production | Set `True` for HTTPS-only CSRF cookies. |
| `USE_X_FORWARDED_PROTO` | Behind proxy | Set `True` if proxy sends `X-Forwarded-Proto`. |

## Local vs Test vs Production

### Local Development

Use this style locally:

```env
DEBUG=True
PAYMENT_API_KEYS=
STRIPE_SECRET_KEY=sk_test_your_key
STRIPE_WEBHOOK_SECRET=whsec_optional_for_local
```

When `PAYMENT_API_KEYS` is empty, API endpoints do not require an API key. That makes local frontend/backend integration easier.

### Automated Tests

Use the dedicated test settings module:

```bash
DJANGO_SETTINGS_MODULE=config.test_settings python manage.py test
```

Test settings use:

- `DEBUG=False`
- in-memory SQLite
- placeholder Stripe keys
- no API-key requirement
- fast password hashing

For unit tests that hit Stripe-related views, mock `payments.stripe_service.stripe_call` or the Stripe SDK methods. Do not call real Stripe APIs in normal unit tests.

### Production/Staging

Use this style:

```env
DEBUG=False
SECRET_KEY=strong-random-secret
ALLOWED_HOSTS=payments.example.com
PAYMENT_API_KEYS=internal-key-1,internal-key-2
STRIPE_SECRET_KEY=sk_live_or_sk_test_key
STRIPE_WEBHOOK_SECRET=whsec_live_or_test_secret
STRIPE_API_VERSION=
FRONTEND_SUCCESS_URL=https://app.example.com/payment/success?session_id={CHECKOUT_SESSION_ID}
FRONTEND_CANCEL_URL=https://app.example.com/payment/cancel
CSRF_TRUSTED_ORIGINS=https://payments.example.com
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
USE_X_FORWARDED_PROTO=True
```

Run migrations:

```bash
python manage.py migrate
```

Serve with Gunicorn:

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

Place Nginx, Caddy, an ingress controller, or another reverse proxy in front for TLS, request size limits, and operational logging.

## API Authentication

Authentication is intentionally simple for a reusable internal payment service.

If `PAYMENT_API_KEYS` is empty:

- All API endpoints are allowed.
- Useful for local development and tests.

If `PAYMENT_API_KEYS` is set:

- Protected API endpoints require one configured key.
- Send the key using either header:

```http
X-Payment-Api-Key: internal-key-1
```

or:

```http
Authorization: Bearer internal-key-1
```

The Stripe webhook endpoint does not require this API key. It is protected by Stripe signature verification through `STRIPE_WEBHOOK_SECRET`.

## Core Concepts

### Project

A `Project` represents one app, tenant, product, or integration. For example:

- `marketplace`
- `booking-app`
- `learning-platform`
- `mobile-app`

Create one project per app or tenant that needs isolated payment ownership.

### ProjectUser

A `ProjectUser` represents a user inside a project. Each `ProjectUser` maps to one Stripe Customer.

The same person can exist in multiple projects as separate `ProjectUser` records if needed.

### LinkedObject

A `LinkedObject` points to a model or record in another app. This avoids hard-coding app-specific models inside the payment service.

Examples:

```text
orders.Order:123
bookings.Booking:booking_abc
subscriptions.Subscription:s_001
invoices.InvoiceSource:42
```

Use linked objects when you want a payment, invoice, checkout session, or refund associated with a business object outside this payment service.

## Endpoint Overview

Base path:

```text
/api/payments/
```

| Endpoint | Methods | Purpose |
| --- | --- | --- |
| `projects/` | `GET`, `POST` | Create/list projects. |
| `projects/<id>/` | `GET`, `PUT`, `DELETE` | Retrieve/update/delete a project. |
| `project-users/` | `GET`, `POST` | Create/list project users and Stripe Customers. |
| `project-users/<id>/` | `GET`, `PUT`, `DELETE` | Retrieve/update/deactivate a project user. |
| `linked-objects/` | `GET`, `POST` | Link payment records to external app models. |
| `linked-objects/<id>/` | `GET`, `PUT`, `DELETE` | Manage linked objects. |
| `setup-intents/` | `GET`, `POST` | Create/list SetupIntents for saving payment methods. |
| `payment-methods/` | `GET`, `POST` | List/attach payment methods. |
| `payment-methods/<id>/` | `GET`, `PUT`, `DELETE` | Retrieve, make default, or detach a payment method. |
| `checkout-sessions/` | `GET`, `POST` | Create/list Stripe Checkout Sessions. |
| `checkout-sessions/<id>/` | `GET`, `DELETE` | Retrieve or expire a Checkout Session. |
| `payment-intents/` | `GET`, `POST` | Create/list direct PaymentIntents. |
| `payment-intents/<id>/` | `GET`, `PUT` | Retrieve, capture, or cancel PaymentIntent. |
| `invoices/` | `GET`, `POST` | Create/list invoices. |
| `invoices/<id>/` | `GET`, `PUT`, `DELETE` | Retrieve or run invoice actions. |
| `bank-connections/` | `GET`, `POST` | Create/list Financial Connections sessions. |
| `bank-connections/<id>/` | `GET`, `DELETE` | Retrieve session or disconnect a bank account. |
| `refunds/` | `GET`, `POST` | Create/list refunds. |
| `webhooks/stripe/` | `POST` | Stripe webhook receiver. |

## Recommended Integration Flow

For most apps, use this order:

1. Create a `Project` for your app or tenant.
2. Create a `ProjectUser` for the paying user.
3. Optionally create a `LinkedObject` for the order/booking/subscription/etc.
4. Use Checkout Session for hosted one-time payments or subscriptions.
5. Use SetupIntent when you only want to save a payment method.
6. Use PaymentIntent when you need a fully custom payment UI.
7. Use Invoices for bill-later or invoice-based flows.
8. Configure Stripe webhooks so local records update after asynchronous Stripe events.

## Example: Create Project

Request:

```http
POST /api/payments/projects/
Content-Type: application/json
```

```json
{
  "name": "Marketplace App",
  "slug": "marketplace",
  "description": "Payments for marketplace app"
}
```

Response:

```json
{
  "status": true,
  "status_code": 201,
  "message": "Project created.",
  "data": {
    "id": 1,
    "name": "Marketplace App",
    "slug": "marketplace",
    "description": "Payments for marketplace app",
    "metadata": {},
    "is_active": true,
    "created_at": "2026-04-18T00:00:00Z",
    "updated_at": "2026-04-18T00:00:00Z"
  }
}
```

## Example: Create Project User

Creating a project user also creates a Stripe Customer.

```http
POST /api/payments/project-users/
Content-Type: application/json
```

```json
{
  "project": 1,
  "external_user_id": "user_123",
  "email": "customer@example.com",
  "name": "Example Customer",
  "metadata": {
    "source": "main-app"
  }
}
```

Important fields:

| Field | Meaning |
| --- | --- |
| `project` | Local project ID. |
| `external_user_id` | User ID from your app. |
| `email` | Customer email sent to Stripe. |
| `name` | Customer name sent to Stripe. |
| `stripe_customer_id` | Read-only local copy of Stripe Customer ID. |

## Example: Create Linked Object

Use this when the payment relates to another model in another app.

```http
POST /api/payments/linked-objects/
Content-Type: application/json
```

```json
{
  "project": 1,
  "project_user": 1,
  "app_label": "orders",
  "model_name": "Order",
  "object_id": "123",
  "relation": "checkout",
  "metadata": {
    "order_number": "ORD-123"
  }
}
```

## Payment Methods

### Recommended Card-Saving Flow

For saving cards, the recommended flow is:

1. Backend creates a SetupIntent.
2. Frontend uses Stripe.js with the returned `client_secret`.
3. Stripe confirms and returns a payment method.
4. Backend can attach/sync the payment method if needed.
5. Optionally make it default.

### Create SetupIntent

```http
POST /api/payments/setup-intents/
Content-Type: application/json
```

```json
{
  "project_user": 1,
  "usage": "off_session",
  "metadata": {
    "purpose": "save-card"
  }
}
```

Response data includes:

| Field | Meaning |
| --- | --- |
| `stripe_setup_intent_id` | Stripe SetupIntent ID. |
| `client_secret` | Send this to frontend Stripe.js. |
| `status` | Stripe SetupIntent status. |

### Attach Payment Method

Use this after Stripe.js gives you a `pm_...` payment method ID, or when attaching an existing Stripe PaymentMethod.

```http
POST /api/payments/payment-methods/
Content-Type: application/json
```

```json
{
  "project_user": 1,
  "payment_method_id": "pm_123",
  "make_default": true
}
```

### List Payment Methods

```http
GET /api/payments/payment-methods/?project_user=1
```

Optional filters:

| Query Param | Meaning |
| --- | --- |
| `project` | Filter by project ID. |
| `project_user` | Filter by project user ID. |

### Make Payment Method Default

```http
PUT /api/payments/payment-methods/1/
```

This updates Stripe Customer `invoice_settings.default_payment_method` and marks the local record as default.

### Detach Payment Method

```http
DELETE /api/payments/payment-methods/1/
```

This detaches the payment method in Stripe and marks the local record inactive.

## Checkout Sessions

Use Checkout Sessions when you want Stripe-hosted checkout pages.

Supported modes:

| Mode | Use Case |
| --- | --- |
| `payment` | One-time payments. |
| `setup` | Collect/save payment method without charging. |
| `subscription` | Subscription checkout with recurring prices. |

### One-Time Payment With Inline Price

```http
POST /api/payments/checkout-sessions/
Content-Type: application/json
```

```json
{
  "project": 1,
  "project_user": 1,
  "linked_object": 1,
  "mode": "payment",
  "amount": 2500,
  "currency": "usd",
  "name": "Premium Plan",
  "quantity": 1
}
```

`amount` is in the smallest currency unit. For USD, `2500` means `$25.00`.

### One-Time Payment With Stripe Price

```json
{
  "project": 1,
  "project_user": 1,
  "linked_object": 1,
  "mode": "payment",
  "line_items": [
    {
      "price": "price_123",
      "quantity": 1
    }
  ]
}
```

### Setup Mode Checkout

Use this if you want Stripe Checkout to collect a payment method without charging.

```json
{
  "project": 1,
  "project_user": 1,
  "mode": "setup",
  "success_url": "http://localhost:3000/payment-methods/success",
  "cancel_url": "http://localhost:3000/payment-methods/cancel"
}
```

Do not send `line_items` with `setup` mode.

### Subscription Checkout

Use recurring prices created in Stripe Dashboard or API.

```json
{
  "project": 1,
  "project_user": 1,
  "linked_object": 1,
  "mode": "subscription",
  "line_items": [
    {
      "price": "price_recurring_123",
      "quantity": 1
    }
  ]
}
```

### Retrieve Checkout Session

```http
GET /api/payments/checkout-sessions/1/
```

### Expire Checkout Session

```http
DELETE /api/payments/checkout-sessions/1/
```

## PaymentIntents

Use PaymentIntents when you want a custom payment flow instead of Stripe-hosted Checkout.

### Create PaymentIntent Without Confirming

```http
POST /api/payments/payment-intents/
Content-Type: application/json
```

```json
{
  "project": 1,
  "project_user": 1,
  "linked_object": 1,
  "amount": 2500,
  "currency": "usd",
  "description": "Order ORD-123"
}
```

### Create And Confirm PaymentIntent

When `confirm` is `true`, `payment_method` is required.

```json
{
  "project": 1,
  "project_user": 1,
  "amount": 2500,
  "currency": "usd",
  "payment_method": "pm_123",
  "confirm": true,
  "setup_future_usage": "off_session"
}
```

### Capture Manual PaymentIntent

```http
PUT /api/payments/payment-intents/1/
Content-Type: application/json
```

```json
{
  "action": "capture"
}
```

### Cancel PaymentIntent

```json
{
  "action": "cancel"
}
```

## Invoices

Use invoices for bill-later, manual billing, or invoice-based business workflows.

### Create Invoice

```http
POST /api/payments/invoices/
Content-Type: application/json
```

```json
{
  "project_user": 1,
  "linked_object": 1,
  "collection_method": "send_invoice",
  "days_until_due": 7,
  "description": "Consulting invoice",
  "items": [
    {
      "amount": 5000,
      "currency": "usd",
      "description": "Consulting"
    }
  ]
}
```

Invoice items are passed through to Stripe `InvoiceItem.create`, so you can also use Stripe-supported item fields such as `price`, `quantity`, or `metadata`.

### Invoice Actions

```http
PUT /api/payments/invoices/1/
Content-Type: application/json
```

```json
{
  "action": "finalize"
}
```

Valid actions:

| Action | Meaning |
| --- | --- |
| `finalize` | Finalize draft invoice. |
| `pay` | Attempt payment. |
| `send` | Send invoice email. |
| `void` | Void invoice. |
| `mark_uncollectible` | Mark invoice uncollectible. |
| `delete` | Delete draft invoice. |

### Delete Invoice

```http
DELETE /api/payments/invoices/1/
```

Stripe only allows deletion for draft invoices.

## Bank Connections

Bank connections use Stripe Financial Connections.

Use this when you need to connect a user bank account, verify ownership, fetch balances, or support bank-based payments depending on your Stripe configuration.

### Create Bank Connection Session

```http
POST /api/payments/bank-connections/
Content-Type: application/json
```

```json
{
  "project_user": 1,
  "permissions": ["payment_method", "balances"],
  "prefetch": ["balances"]
}
```

Response data includes `client_secret`, which the frontend uses with Stripe.js to launch the Financial Connections flow.

Permissions:

| Permission | Meaning |
| --- | --- |
| `payment_method` | Allow collecting bank account as a payment method. |
| `balances` | Allow balance access. |
| `transactions` | Allow transaction access. |
| `ownership` | Allow account ownership access. |

If you send `prefetch`, the same value must also exist in `permissions`.

### Retrieve Bank Connection Session

```http
GET /api/payments/bank-connections/1/
```

### Disconnect Bank Account

```http
DELETE /api/payments/bank-connections/1/?account_id=fa_123
```

The `account_id` is a Stripe Financial Connections account ID.

## Refunds

### Create Refund

```http
POST /api/payments/refunds/
Content-Type: application/json
```

```json
{
  "project": 1,
  "project_user": 1,
  "payment_intent": "pi_123",
  "amount": 1000,
  "reason": "requested_by_customer",
  "metadata": {
    "ticket": "SUP-123"
  }
}
```

If `amount` is omitted, Stripe refunds the full remaining amount.

Valid reasons:

- `duplicate`
- `fraudulent`
- `requested_by_customer`

## Webhooks

Stripe events are asynchronous. Configure webhooks so local records stay updated after payment, invoice, refund, and checkout changes.

Webhook endpoint:

```text
POST /api/payments/webhooks/stripe/
```

### Local Webhook Testing

Install Stripe CLI and run:

```bash
stripe login
stripe listen --forward-to localhost:8000/api/payments/webhooks/stripe/
```

Stripe CLI will print a webhook secret like:

```text
whsec_...
```

Put it in `.env`:

```env
STRIPE_WEBHOOK_SECRET=whsec_from_stripe_cli
```

Restart the Django server after changing `.env`.

Trigger a test event:

```bash
stripe trigger checkout.session.completed
```

### Production Webhook Setup

In Stripe Dashboard:

1. Go to Developers.
2. Go to Webhooks.
3. Add endpoint.
4. Use URL: `https://payments.example.com/api/payments/webhooks/stripe/`.
5. Select relevant events.
6. Copy the signing secret into `STRIPE_WEBHOOK_SECRET`.

Recommended events to start with:

- `checkout.session.completed`
- `checkout.session.expired`
- `payment_intent.succeeded`
- `payment_intent.payment_failed`
- `payment_intent.canceled`
- `invoice.created`
- `invoice.finalized`
- `invoice.paid`
- `invoice.payment_failed`
- `invoice.voided`
- `payment_method.attached`
- `charge.refunded`

Webhook events are stored by Stripe event ID, so repeated events are handled idempotently.

## Stripe Dashboard Setup

Before using real flows, check these in Stripe Dashboard:

1. Enable payment methods you want to support.
2. Create recurring prices if using subscriptions.
3. Configure customer emails and branding if using Checkout or invoices.
4. Enable Financial Connections if using bank account APIs.
5. Add webhook endpoint for staging/production.
6. Use test mode keys locally and staging keys/live keys only in the correct environment.

## Common Frontend Usage

### Checkout Redirect Flow

Backend creates Checkout Session and returns `data.url`.

Frontend redirects:

```js
window.location.href = response.data.url;
```

### SetupIntent Flow With Stripe.js

Backend creates SetupIntent and returns `client_secret`.

Frontend confirms setup with Stripe.js:

```js
const result = await stripe.confirmSetup({
  clientSecret: clientSecretFromBackend,
  elements,
  confirmParams: {
    return_url: 'http://localhost:3000/payment-methods/success',
  },
});
```

### Financial Connections Flow

Backend creates bank connection session and returns `client_secret`.

Frontend uses Stripe.js Financial Connections APIs with that client secret. The exact frontend call depends on your Stripe.js integration and enabled products.

## Error Format

Validation errors also follow the standard shape:

```json
{
  "status": false,
  "status_code": 400,
  "message": "Validation error.",
  "data": {
    "field_name": ["This field is required."]
  }
}
```

Stripe errors follow the same envelope:

```json
{
  "status": false,
  "status_code": 400,
  "message": "Stripe error message",
  "data": {}
}
```

Duplicate records usually return:

```json
{
  "status": false,
  "status_code": 409,
  "message": "A record with these values already exists.",
  "data": {
    "detail": "..."
  }
}
```

## Operational Notes

- Do not expose this service publicly without `PAYMENT_API_KEYS` or another auth layer.
- Use HTTPS in production.
- Store Stripe keys in environment variables or a secret manager, not in git.
- Keep test and live Stripe keys separate.
- Do not log card data. This service only stores Stripe tokens/IDs and Stripe response mirrors.
- Use webhooks as the source of truth for asynchronous payment completion.
- Use database backups in production.
- Consider PostgreSQL for production instead of SQLite.
- Add rate limiting at the reverse proxy or API gateway.

## Database Notes

Default local DB is SQLite:

```env
DB_ENGINE=django.db.backends.sqlite3
DB_NAME=db.sqlite3
```

For PostgreSQL, install a PostgreSQL driver and configure:

```env
DB_ENGINE=django.db.backends.postgresql
DB_NAME=payments
DB_USER=payments_user
DB_PASSWORD=strong-password
DB_HOST=localhost
DB_PORT=5432
```

If using PostgreSQL, add the driver to `requirements.txt`, for example:

```text
psycopg[binary]>=3.2,<4.0
```

## Quick Smoke Test

After running migrations and starting the server:

```bash
curl -X POST http://127.0.0.1:8000/api/payments/projects/ \
  -H 'Content-Type: application/json' \
  -d '{"name":"Test App","slug":"test-app"}'
```

Then create a project user:

```bash
curl -X POST http://127.0.0.1:8000/api/payments/project-users/ \
  -H 'Content-Type: application/json' \
  -d '{"project":1,"external_user_id":"user_1","email":"user@example.com","name":"Test User"}'
```

This second request requires a valid `STRIPE_SECRET_KEY` because it creates a Stripe Customer.

If `PAYMENT_API_KEYS` is configured, include:

```bash
-H 'X-Payment-Api-Key: internal-key-1'
```

## Troubleshooting

### `STRIPE_SECRET_KEY is not configured`

Set `STRIPE_SECRET_KEY` in `.env` and restart the server.

### `Stripe authentication failed`

Your Stripe key is missing, invalid, or from the wrong environment.

### `Invalid webhook signature`

`STRIPE_WEBHOOK_SECRET` does not match the webhook source. Use the secret from Stripe CLI for local testing and the Dashboard endpoint secret for production.

### `DisallowedHost`

Add the hostname to `ALLOWED_HOSTS`.

### `403 Permission denied`

If `PAYMENT_API_KEYS` is set, include `X-Payment-Api-Key` or `Authorization: Bearer`.

### Checkout Session rejects payload

Check the mode:

- `payment` can use inline `amount/currency/name` or `line_items`.
- `setup` must not include `line_items`.
- `subscription` must include recurring price `line_items`.

## Current Verification Status

Syntax compilation has been checked with:

```bash
python3 -m py_compile manage.py config/*.py payments/*.py payments/migrations/*.py
```

Full Django checks, migrations, and tests require installing dependencies first:

```bash
pip install -r requirements.txt
python manage.py check
python manage.py migrate
DJANGO_SETTINGS_MODULE=config.test_settings python manage.py test
```
