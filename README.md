# Online Pizza Ordering and Delivery Management System

A full-stack educational pizza ordering application. Customers can browse vegetarian and non-vegetarian pizzas, register and log in, place delivery orders, view their own order history, and cancel pending orders. Menu and order data are stored in Supabase PostgreSQL; authentication is handled by Supabase Auth.

This is an independent student project and is not affiliated with Pizza Hut. Product names, prices, and visual branding are sample content. Payments and real delivery are not supported.

## Problem Statement

Customers need a simple way to view menu options, place food orders, and review order status. This project demonstrates that workflow with a responsive interface, authenticated sessions, a backend API, and a hosted relational database.

## Objectives

- Build a responsive desktop and mobile ordering interface.
- Provide account registration, login, logout, and session management.
- Retrieve the menu from an online PostgreSQL database.
- Save, retrieve, and update customer orders through server-side APIs.
- Restrict order access to the authenticated owner with Supabase Row Level Security.

## Features

- Twelve sample pizzas, divided into six vegetarian and six non-vegetarian items.
- Menu filters, dietary labels, and cart quantity/price totals.
- Supabase Auth registration, email confirmation support, login, and logout.
- Delivery details form and server-validated order placement.
- Order history and cancellation of pending orders.
- Responsive interface and validation/error messages.
- Supabase RLS policies and database-side price calculation.

## Technology Stack

- Frontend: HTML5, CSS3, vanilla JavaScript
- Backend: Python 3 standard library HTTP server
- Authentication and database: Supabase Auth and Supabase PostgreSQL
- Database API: Supabase Data API (PostgREST) and PostgreSQL RPC functions
- Tests: Python `unittest`

## Frontend Architecture and Technologies

`index.html` contains the accessible page structure, login/registration dialog, cart, order form, and order history. `style.css` provides the responsive layouts and components. `script.js` loads menu/order data from the same-origin backend API, renders the UI, validates form interactions, and displays API errors.

## Backend Architecture and Technologies

`server.py` serves the frontend and exposes JSON API endpoints. It validates input, calls Supabase Auth/PostgREST over HTTPS, stores Supabase access/refresh tokens in server memory, and sends an opaque `HttpOnly`, `SameSite=Lax` session cookie to the browser. The server never returns the tokens to client-side JavaScript.

Sessions are intentionally in memory for this local student demo; restarting the server signs users out. A production deployment should use HTTPS, a durable encrypted session store, request rate limiting, logging/monitoring, and production-grade server infrastructure.

## Supabase Database Integration

The project uses the Supabase project `pizza-ordering-capstone` in the Mumbai region. The Supabase project URL is configured locally and the menu is read from the hosted database. Authentication is handled by Supabase Auth. Orders are inserted and retrieved from PostgreSQL using authenticated requests and RLS.

The schema and seed data are in [`supabase_schema.sql`](./supabase_schema.sql). It creates the tables and functions below, enables RLS, defines customer ownership policies, and seeds the sample menu. It is safe to rerun to refresh the seed items and policies.

### Database Schema / Tables

- `pizzas`: menu name, description, price, emoji, dietary category, and active flag. Active items are readable by anonymous and authenticated users.
- `orders`: owning Supabase Auth user, delivery details, status, total, and creation time. Customers can only read their own orders and cancel their own pending orders.
- `order_items`: pizza, quantity, and price recorded at order time. Access is restricted to the owner of the parent order.
- Supabase-managed `auth.users`: email/password identity and registration metadata.

`place_order` calculates the total from current database prices and inserts an order and its items in one PostgreSQL transaction. `cancel_order` permits cancellation only for the authenticated customer's pending order.

## Authentication and Authorization

Registration and password verification use Supabase Auth. If email confirmation is enabled in the Supabase project, the interface asks the user to confirm their email before logging in. Auth tokens are held server-side; the browser receives only the opaque session cookie.

Authorization for customer data is enforced by PostgreSQL RLS policies using `auth.uid()`, not by trusting user IDs supplied by the frontend. The application currently has customer roles only; no staff/admin management interface is implemented.

## API Endpoints and Documentation

All application endpoints are served by `server.py`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Check app configuration |
| `GET` | `/api/menu` | Retrieve active pizzas from Supabase |
| `POST` | `/api/auth/register` | Register with Supabase Auth |
| `POST` | `/api/auth/login` | Sign in and create a server session |
| `POST` | `/api/auth/logout` | Revoke the Supabase session and clear the cookie |
| `GET` | `/api/auth/me` | Return the current authenticated user |
| `POST` | `/api/orders` | Validate and place an order |
| `GET` | `/api/orders` | Retrieve the current user's recent orders |
| `POST` | `/api/orders/cancel` | Cancel a pending owned order |

Requests with a JSON body use `Content-Type: application/json`. Order creation accepts `customer_name`, `delivery_address`, and `items` containing `pizza_id` and `quantity`. The backend validates the payload and the database calculates prices.

Supabase documentation:

- [Supabase Auth](https://supabase.com/docs/guides/auth)
- [Supabase Data API](https://supabase.com/docs/guides/api)
- [Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [Supabase API keys](https://supabase.com/docs/guides/api/api-keys)

## AI Integration Details

Not applicable. This project does not use an AI model or AI API.

## Project Folder Structure

```text
pizza_hut_project/
├── index.html
├── style.css
├── script.js
├── server.py
├── test_server.py
├── supabase_schema.sql
├── README.md
├── Project_Presentation.pptx
├── Project_Presentation.pdf
├── .env.example
├── .gitignore
└── screenshots/
    ├── app-menu.png
    ├── api-menu.png
    ├── presentation-cover.png
    ├── readme.png
    └── supabase-schema.png
```

## Installation and Setup Instructions

Requirements: Python 3.10+ and an internet connection.

1. In the Supabase SQL Editor for your project, run the contents of `supabase_schema.sql`. The schema has already been applied to the student project database.
2. Copy `.env.example` to `.env`.
3. In Supabase Project Settings → API Keys, copy the project URL and **publishable** key into `.env` as `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. Never use or expose a Supabase secret/service-role key in this application.
4. In a terminal opened in the project folder, run `py -3 server.py` on Windows or `python3 server.py` on macOS/Linux.
5. Open `http://127.0.0.1:8000`.
6. To run backend tests, run `py -3 -m unittest -v`.

Do not open `index.html` directly or use a separate static Live Server: the frontend needs the Python API server. The `.env` file is ignored by Git and must not be uploaded to a public repository.

## Environment Variables Configuration

Create a local `.env` file based on `.env.example`:

```dotenv
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_PUBLISHABLE_KEY=sb_publishable_your_key
```

The publishable key is used only as the public API identifier; database permissions are enforced by RLS. Never place a Supabase secret/service-role key, database password, or user credential in source control.

## Application Screenshots

The evidence below was captured from the running application, the live API, the published project README, and the repository schema. The application is still a local demo; the schema screenshot documents the deployed SQL schema source.

- [Responsive menu and dietary filters](screenshots/app-menu.png)
- [Live menu API response](screenshots/api-menu.png)
- [Supabase schema source](screenshots/supabase-schema.png)
- [GitHub README](screenshots/readme.png)
- [Presentation first page](screenshots/presentation-cover.png)

The capstone presentation is available as [PowerPoint](Project_Presentation.pptx) and [PDF](Project_Presentation.pdf).

## Deployment Details

- Database: hosted Supabase project, Mumbai region.
- Application: currently run locally at `http://127.0.0.1:8000`; it has not yet been deployed to a public web host.
- For a public deployment, configure the environment variables in the hosting provider, use HTTPS, restrict allowed origins, enable appropriate Supabase Auth email settings, and use a durable secure session strategy.

## Tests

`py -3 -m unittest -v` runs four backend tests with a mocked Supabase API: authentication/session flow, menu and order API behavior, invalid-order validation, and untrusted-origin rejection. The live menu endpoint has also been checked against the configured Supabase project.

## Future Enhancements

- Deploy the application with HTTPS and a persistent secure session store.
- Add staff/admin authorization and menu CRUD.
- Add delivery tracking, coupons, and order status notifications.
- Integrate a payment provider using its hosted checkout and server-side webhooks.
- Add end-to-end testing against a dedicated Supabase test project.

## References and Documentation

- [Supabase documentation](https://supabase.com/docs)
- [Python `http.server`](https://docs.python.org/3/library/http.server.html)
- [Python `urllib`](https://docs.python.org/3/library/urllib.html)
- [Pizza Hut](https://www.pizzahut.com/) — inspiration only; no affiliation or proprietary assets are used.
