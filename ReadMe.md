# Stock & Order Manager

A full-stack inventory and order management web application built with **Python (Flask)** and **SQLite**, featuring session-based authentication, role-based access control (`manager` / `user`), case- and diacritic-insensitive search, low-stock alerts, order history tracking, and CSV reporting.

## Key Features

- **Authentication & Registration:** User registration (`/register`), login (`/login`) with hashed passwords (`werkzeug.security`), and session logout (`/logout`).
- **Role-Based Access Control (RBAC):**
  - `manager`: Full CRUD access over products (`add`, `edit`, `delete`) plus CSV exports for inventory and orders.
  - `user`: View inventory, search/filter products, place orders, and inspect order history.
- **Search & Stock Filtering:** Case- and diacritic-insensitive product search using Unicode `NFKD` normalization, combined with stock-level filters (`All products`, `Low stock`, `Out of stock`).
- **Low-Stock Alerts:** Global alert banner for critical stock (`<= 5` units) and visual row highlighting in the inventory table.
- **Atomic Order Processing & History (`/orders`):** Placing an order atomically decrements product stock and records the transaction (`product_id`, `quantity`, `unit_price`, `total_price`, `created_by`, `date`) in the `orders` table.
- **CSV Export:** Downloadable reports for order history (`/export/orders.csv`) and product inventory (`/export/products.csv`).

## Project Structure

```text
stock-manager/
├── app.py
├── tests/
│   └── test_app.py
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   └── orders.html
├── static/
│   └── style.css
└── README.md