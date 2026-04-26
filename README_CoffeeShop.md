# Coffee Shop Management System

## Course
Database Systems — Birzeit University

## Students
| Name | ID |
|------|----|
| Abdulrahman Sawalmeh | 1221574 |
| Sameh Abulatifeh | 1220257 |

## Project Description
A full-stack web application for managing a coffee shop chain. The system covers three main roles: **Admin**, **POS (Point of Sale)**, and **Warehouse**, each with their own interface and functionality.

## Tech Stack
- **Backend:** Python / Flask
- **Database:** MySQL
- **Frontend:** HTML, CSS (Jinja2 templates)

## Features

### Admin
- Manage employees, salaries, and shifts
- View sales charts and transactions
- Handle purchase orders and supplier management
- Manage warehouse and branch purchasing

### POS
- Process customer transactions
- Generate receipts
- Handle table setup and transfers

### Warehouse
- Track inventory and stock transfers
- Manage purchase orders
- Handle warehouse setup

## Database
The database (`COFFEESHOP`) includes the following tables:
- `Employee`, `Branch`, `Shifts`
- `Customer`, `MenuItem`, `CafeTable`
- `InventoryProduct`, `Warehouse`, `Supplier`
- `PurchaseOrder` and related tables

## How to Run
1. Install dependencies:
   ```bash
   pip install flask mysql-connector-python
   ```
2. Set up the database:
   ```bash
   mysql -u root -p < sql/schema.sql
   mysql -u root -p < sql/seed.sql
   ```
3. Run the app:
   ```bash
   python app.py
   ```
4. Open `http://localhost:5000` in your browser
