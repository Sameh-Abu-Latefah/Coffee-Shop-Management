from flask import Blueprint, render_template, request, redirect, flash, url_for
from db import get_conn
from datetime import datetime, timedelta

admin_bp = Blueprint("admin", __name__, template_folder="templates")


# ----------------------------
# Jinja filter: unified units
# ----------------------------
@admin_bp.app_template_filter("fmt_qty")
def fmt_qty(value, unit, kind="qty"):
    if value is None:
        value = 0

    if kind == "rate":
        dec = 3 if unit in ("ml", "g") else 2
    else:
        dec = 2

    if unit == "ml":
        v = round(float(value) / 1000.0, dec)
        return f"{v} L/day" if kind == "rate" else f"{v} L"
    elif unit == "g":
        v = round(float(value) / 1000.0, dec)
        return f"{v} kg/day" if kind == "rate" else f"{v} kg"
    else:
        if kind == "rate":
            v = round(float(value), 2)
            return f"{v} pcs/day"
        return f"{int(value)} pcs"


# ----------------------------
# Admin Home
# ----------------------------
@admin_bp.get("/")
def admin_home():
    return render_template("admin.html")


# ----------------------------
# Admin Transactions (Fixed SQL)
# ----------------------------
@admin_bp.get("/transactions")
def admin_transactions():
    period = (request.args.get("period", "day") or "day").strip()
    status = (request.args.get("status", "") or "").strip()

    year = (request.args.get("year", "") or "").strip()
    month = (request.args.get("month", "") or "").strip()
    date_str = (request.args.get("date", "") or "").strip()

    now = datetime.now()
    if not year:
        year = str(now.year)
    if not month:
        month = str(now.month)
    if not date_str:
        date_str = now.strftime("%Y-%m-%d")

    if period == "year":
        start = datetime(int(year), 1, 1)
        end = datetime(int(year) + 1, 1, 1)
    elif period == "month":
        y = int(year)
        m = int(month)
        start = datetime(y, m, 1)
        end = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
    else:
        base = datetime.strptime(date_str, "%Y-%m-%d")
        start = base
        end = base + timedelta(days=1)

    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    # Summary
    sum_sql = """
        SELECT
          COUNT(*) AS invoices_count,
          COALESCE(SUM(CASE WHEN transaction_status='Paid' THEN paid_amount ELSE 0 END), 0) AS paid_total
        FROM POSTransaction
        WHERE order_datetime >= %s AND order_datetime < %s
          AND (%s = '' OR transaction_status = %s)
    """
    cur.execute(sum_sql, (start, end, status, status))
    summary = cur.fetchone() or {"invoices_count": 0, "paid_total": 0}

    # Breakdown
    breakdown = []
    if period == "year":
        b_sql = """
            SELECT
              MONTH(order_datetime) AS m,
              COALESCE(SUM(CASE WHEN transaction_status='Paid' THEN paid_amount ELSE 0 END), 0) AS revenue
            FROM POSTransaction
            WHERE order_datetime >= %s AND order_datetime < %s
              AND (%s = '' OR transaction_status = %s)
            GROUP BY m
            ORDER BY m
        """
        cur.execute(b_sql, (start, end, status, status))
        rows = cur.fetchall()
        rev_by_month = {r["m"]: float(r["revenue"] or 0) for r in rows}
        month_names = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
        for i in range(1, 13):
            breakdown.append({"label": month_names[i-1], "revenue": rev_by_month.get(i, 0.0)})

    elif period == "month":
        b_sql = """
            SELECT
              DATE(order_datetime) AS d,
              COALESCE(SUM(CASE WHEN transaction_status='Paid' THEN paid_amount ELSE 0 END), 0) AS revenue
            FROM POSTransaction
            WHERE order_datetime >= %s AND order_datetime < %s
              AND (%s = '' OR transaction_status = %s)
            GROUP BY d
            ORDER BY d
        """
        cur.execute(b_sql, (start, end, status, status))
        rows = cur.fetchall()
        breakdown = [{"label": str(r["d"]), "revenue": float(r["revenue"] or 0)} for r in rows]

    # Daily invoices list
    invoices = []
    if period == "day":
        list_sql = """
            SELECT TransactionID, BranchID, EmployeeID, CustomerID, TableID,
                   order_datetime, transaction_status, order_type,
                   payment_method, paid_amount, paid_datetime
            FROM POSTransaction
            WHERE order_datetime >= %s AND order_datetime < %s
              AND (%s = '' OR transaction_status = %s)
            ORDER BY order_datetime DESC
            LIMIT 500
        """
        cur.execute(list_sql, (start, end, status, status))
        invoices = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        "admin_transactions.html",
        period=period,
        status=status,
        year=year,
        month=month,
        date_value=date_str,
        start=start,
        end=end,
        summary=summary,
        breakdown=breakdown,
        invoices=invoices
    )


# ----------------------------
# Purchasing - Warehouse Plan (GET)
# ----------------------------
@admin_bp.get("/purchasing/warehouse")
def purchasing_warehouse():
    warehouse_id = (request.args.get("warehouse_id", "1") or "1").strip()
    days = int(request.args.get("days", "30") or "30")
    cover_days = int(request.args.get("cover_days", "14") or "14")
    status = (request.args.get("status", "Paid") or "Paid").strip()

    end = datetime.now()
    start = end - timedelta(days=days)

    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    sql = """
    SELECT
      wi.WarehouseID,
      wi.ProductID,
      p.pname,
      p.unit_of_measure,
      wi.stock_quantity,
      wi.incoming_quantity,
      wi.alert_quantity,

      COALESCE(bneed.total_forecast, 0) AS branches_forecast_qty,

      GREATEST(0, ROUND(
        COALESCE(bneed.total_forecast, 0) + wi.alert_quantity
        - (wi.stock_quantity + wi.incoming_quantity)
      , 2)) AS suggested_purchase_qty,

      sp.SupplierID,
      s.sname,
      s.PhoneNumber AS supplier_phone,
      COALESCE(sp.LeadTimeDays, NULL) AS LeadTimeDays,
      COALESCE(sp.LastCost, NULL) AS LastCost
    FROM WarehouseInventory wi
    JOIN InventoryProduct p ON p.ProductID = wi.ProductID
    LEFT JOIN (
      SELECT
        ing.ProductID,
        ROUND((SUM(ti.Quantity * ing.qty_required) / %s) * %s, 2) AS total_forecast
      FROM POSTransaction t
      JOIN TransactionItem ti ON ti.TransactionID = t.TransactionID
      JOIN MenuItemIngredient ing ON ing.MenuItemID = ti.MenuItemID
      WHERE t.order_datetime >= %s
        AND t.order_datetime < %s
        AND (%s = '' OR t.transaction_status = %s)
      GROUP BY ing.ProductID
    ) bneed ON bneed.ProductID = wi.ProductID
    LEFT JOIN SupplierProduct sp ON sp.ProductID = wi.ProductID
    LEFT JOIN Supplier s ON s.SupplierID = sp.SupplierID
    WHERE wi.WarehouseID = %s
    ORDER BY suggested_purchase_qty DESC, p.pname;
    """

    params = [days, cover_days, start, end, status, status, warehouse_id]
    cur.execute(sql, params)
    rows = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        "admin_purchasing_warehouse.html",
        warehouse_id=int(warehouse_id),
        days=days,
        cover_days=cover_days,
        status=status,
        rows=rows
    )


# ----------------------------
# Create PO (POST) - AUTO supplier by ProductID
# ----------------------------
@admin_bp.post("/purchase-orders/create")
def create_purchase_order():
    warehouse_id = int(request.form.get("warehouse_id"))

    product_ids = request.form.getlist("product_id")
    qtys = request.form.getlist("qty")

    requested = []
    for pid, q in zip(product_ids, qtys):
        q = float(q or 0)
        if q > 0:
            requested.append((int(pid), q))

    if not requested:
        flash("No quantities > 0", "warning")
        return redirect(url_for("admin.purchasing_warehouse", warehouse_id=warehouse_id))

    conn = get_conn()
    cur = conn.cursor(dictionary=True)
    cur2 = conn.cursor()

    pids = [pid for pid, _ in requested]
    placeholders = ",".join(["%s"] * len(pids))

    cur.execute(f"""
        SELECT ProductID, SupplierID
        FROM SupplierProduct
        WHERE ProductID IN ({placeholders})
    """, pids)
    rows = cur.fetchall()
    prod_to_supplier = {r["ProductID"]: r["SupplierID"] for r in rows}

    missing = [pid for pid, _ in requested if pid not in prod_to_supplier]
    if missing:
        cur.close()
        conn.close()
        flash(f"Missing supplier mapping for ProductID(s): {missing}", "danger")
        return redirect(url_for("admin.purchasing_warehouse", warehouse_id=warehouse_id))

    supplier_groups = {}
    for pid, q in requested:
        sid = prod_to_supplier[pid]
        supplier_groups.setdefault(sid, []).append((pid, q))

    created_pos = []

    for supplier_id, items in supplier_groups.items():
        cur2.execute("""
            INSERT INTO PurchaseOrder (SupplierID, WarehouseID, OrderDateTime, order_status)
            VALUES (%s, %s, NOW(), 'Pending')
        """, (supplier_id, warehouse_id))
        po_id = cur2.lastrowid
        created_pos.append(po_id)

        for pid, q in items:
            cur2.execute("""
                INSERT INTO PurchaseOrderItem (PO_ID, ProductID, quantity, UnitCost)
                VALUES (%s, %s, %s, 0)
            """, (po_id, pid, q))

            cur2.execute("""
                UPDATE WarehouseInventory
                SET incoming_quantity = incoming_quantity + %s
                WHERE WarehouseID = %s AND ProductID = %s
            """, (q, warehouse_id, pid))

    conn.commit()
    cur2.close()
    cur.close()
    conn.close()

    flash(f"PO(s) created: {created_pos}. Incoming updated.", "success")
    return redirect(url_for("admin.purchase_order_detail", po_id=created_pos[0]))


# ----------------------------
# Purchase Orders List + Detail + Receive
# ----------------------------
@admin_bp.get("/purchase-orders")
def admin_purchase_orders():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT
          po.PO_ID,
          po.WarehouseID,
          po.SupplierID,
          s.sname,
          s.PhoneNumber AS supplier_phone,
          po.OrderDateTime,
          po.order_status,
          po.received_datetime,
          COUNT(poi.ProductID) AS items_count,
          COALESCE(SUM(poi.quantity), 0) AS total_qty
        FROM PurchaseOrder po
        LEFT JOIN Supplier s ON s.SupplierID = po.SupplierID
        LEFT JOIN PurchaseOrderItem poi ON poi.PO_ID = po.PO_ID
        GROUP BY po.PO_ID, po.WarehouseID, po.SupplierID, s.sname, s.PhoneNumber,
                 po.OrderDateTime, po.order_status, po.received_datetime
        ORDER BY po.PO_ID DESC
        LIMIT 300
    """)
    rows = cur.fetchall()

    cur.close()
    conn.close()
    return render_template("admin_purchase_orders.html", rows=rows)


@admin_bp.get("/purchase-orders/<int:po_id>")
def purchase_order_detail(po_id):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT
          po.PO_ID, po.WarehouseID, po.SupplierID,
          s.sname, s.PhoneNumber AS supplier_phone,
          po.OrderDateTime, po.order_status, po.received_datetime
        FROM PurchaseOrder po
        LEFT JOIN Supplier s ON s.SupplierID = po.SupplierID
        WHERE po.PO_ID = %s
    """, (po_id,))
    po = cur.fetchone()

    if not po:
        cur.close()
        conn.close()
        return "PO not found", 404

    # NOTE: This assumes PurchaseOrderItem has required_qty and shortage_qty (as in your partner's file).
    cur.execute("""
        SELECT poi.ProductID,
               p.pname,
               p.unit_of_measure,
               poi.quantity,
               poi.required_qty,
               poi.shortage_qty,
               COALESCE(wi.stock_quantity, 0)    AS stock_quantity,
               COALESCE(wi.incoming_quantity, 0) AS incoming_quantity,
               COALESCE(wi.alert_quantity, 0)    AS alert_quantity
        FROM PurchaseOrderItem poi
        JOIN InventoryProduct p ON p.ProductID = poi.ProductID
        LEFT JOIN WarehouseInventory wi
          ON wi.WarehouseID = %s AND wi.ProductID = poi.ProductID
        WHERE poi.PO_ID = %s
        ORDER BY p.pname
    """, (po["WarehouseID"], po_id))
    items = cur.fetchall()

    cur.close()
    conn.close()

    return render_template("admin_purchase_order_detail.html", po=po, items=items)


@admin_bp.post("/purchase-orders/<int:po_id>/receive")
def receive_purchase_order(po_id):
    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT PO_ID, WarehouseID, order_status
        FROM PurchaseOrder
        WHERE PO_ID = %s
    """, (po_id,))
    po = cur.fetchone()

    if not po:
        cur.close()
        conn.close()
        flash("PO not found", "danger")
        return redirect(url_for("admin.admin_purchase_orders"))

    if po["order_status"] != "Pending":
        cur.close()
        conn.close()
        flash("PO is not Pending", "warning")
        return redirect(url_for("admin.purchase_order_detail", po_id=po_id))

    warehouse_id = po["WarehouseID"]

    cur.execute("""
        SELECT ProductID, quantity
        FROM PurchaseOrderItem
        WHERE PO_ID = %s
    """, (po_id,))
    items = cur.fetchall()

    if not items:
        cur.close()
        conn.close()
        flash("PO has no items", "warning")
        return redirect(url_for("admin.purchase_order_detail", po_id=po_id))

    cur2 = conn.cursor()

    for it in items:
        pid = it["ProductID"]
        qty = float(it["quantity"] or 0)

        cur2.execute("""
            INSERT INTO WarehouseInventory (WarehouseID, ProductID, stock_quantity, incoming_quantity, alert_quantity)
            VALUES (%s, %s, 0, 0, 0)
            ON DUPLICATE KEY UPDATE WarehouseID = WarehouseID
        """, (warehouse_id, pid))

        cur2.execute("""
            UPDATE WarehouseInventory
            SET
              stock_quantity = stock_quantity + %s,
              incoming_quantity = GREATEST(0, incoming_quantity - %s)
            WHERE WarehouseID = %s AND ProductID = %s
        """, (qty, qty, warehouse_id, pid))

    cur2.execute("""
        UPDATE PurchaseOrder
        SET order_status = 'Received',
            received_datetime = NOW()
        WHERE PO_ID = %s
    """, (po_id,))

    conn.commit()
    cur2.close()
    cur.close()
    conn.close()

    flash(f"PO #{po_id} received. Stock updated.", "success")
    return redirect(url_for("admin.purchase_order_detail", po_id=po_id))


# ----------------------------
# Admin Salaries
# ----------------------------
@admin_bp.get("/salaries")
def admin_salaries():
    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT EmployeeID, ename, Duty, Salary, PrimaryPhoneNumber
        FROM Employee
        ORDER BY EmployeeID
    """)
    rows = cur.fetchall()

    cur.close()
    conn.close()

    return render_template("admin_salaries.html", rows=rows)


# ----------------------------
# Admin Charts
# ----------------------------
@admin_bp.get("/charts")
def admin_charts():
    days = int(request.args.get("days", "30") or "30")
    status = (request.args.get("status", "Paid") or "Paid").strip()

    end = datetime.now()
    start = end - timedelta(days=days)

    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    # 1) Top Employees
    cur.execute("""
        SELECT
          e.EmployeeID,
          e.ename,
          COALESCE(SUM(CASE WHEN t.transaction_status='Paid' THEN t.paid_amount ELSE 0 END), 0) AS total_sales
        FROM POSTransaction t
        JOIN Employee e ON e.EmployeeID = t.EmployeeID
        WHERE t.order_datetime >= %s AND t.order_datetime < %s
          AND (%s = '' OR t.transaction_status = %s)
        GROUP BY e.EmployeeID, e.ename
        ORDER BY total_sales DESC
        LIMIT 10
    """, (start, end, status, status))
    top_employees = cur.fetchall()

    # 2) Top Customers
    cur.execute("""
        SELECT
          c.CustomerID,
          c.cname,
          COALESCE(SUM(CASE WHEN t.transaction_status='Paid' THEN t.paid_amount ELSE 0 END), 0) AS total_spent
        FROM POSTransaction t
        JOIN Customer c ON c.CustomerID = t.CustomerID
        WHERE t.CustomerID IS NOT NULL
          AND t.order_datetime >= %s AND t.order_datetime < %s
          AND (%s = '' OR t.transaction_status = %s)
        GROUP BY c.CustomerID, c.cname
        ORDER BY total_spent DESC
        LIMIT 10
    """, (start, end, status, status))
    top_customers = cur.fetchall()

    # 3) Top Menu Items
    cur.execute("""
        SELECT
          m.MenuItemID,
          m.iname,
          COALESCE(SUM(ti.Quantity), 0) AS qty_sold,
          COALESCE(SUM(ti.Quantity * m.Price), 0) AS revenue_est
        FROM POSTransaction t
        JOIN TransactionItem ti ON ti.TransactionID = t.TransactionID
        JOIN MenuItem m ON m.MenuItemID = ti.MenuItemID
        WHERE t.order_datetime >= %s AND t.order_datetime < %s
          AND (%s = '' OR t.transaction_status = %s)
        GROUP BY m.MenuItemID, m.iname
        ORDER BY qty_sold DESC
        LIMIT 10
    """, (start, end, status, status))
    top_items = cur.fetchall()

    cur.close()
    conn.close()

    emp_labels = [r["ename"] for r in top_employees]
    emp_values = [float(r["total_sales"] or 0) for r in top_employees]

    cust_labels = [r["cname"] for r in top_customers]
    cust_values = [float(r["total_spent"] or 0) for r in top_customers]

    item_labels = [r["iname"] for r in top_items]
    item_qty = [float(r["qty_sold"] or 0) for r in top_items]
    item_rev = [float(r["revenue_est"] or 0) for r in top_items]

    return render_template(
        "admin_charts.html",
        days=days,
        status=status,
        start=start,
        end=end,
        emp_labels=emp_labels,
        emp_values=emp_values,
        cust_labels=cust_labels,
        cust_values=cust_values,
        item_labels=item_labels,
        item_qty=item_qty,
        item_rev=item_rev
    )

@admin_bp.get("/purchasing/branch")
def purchasing_branch():
    branch_id = int((request.args.get("branch_id", "1") or "1").strip())
    warehouse_id = int((request.args.get("warehouse_id", "1") or "1").strip())

    days = int(request.args.get("days", "30") or "30")
    cover_days = int(request.args.get("cover_days", "14") or "14")
    status = (request.args.get("status", "Paid") or "Paid").strip()

    end = datetime.now()
    start = end - timedelta(days=days)

    conn = get_conn()
    cur = conn.cursor(dictionary=True)

    sql = """
    SELECT
      bi.BranchID,
      bi.ProductID,
      p.pname,
      p.unit_of_measure,
      p.package_size_in_base_unit,

      bi.stock_quantity   AS branch_stock_packages,
      bi.alert_quantity   AS branch_alert_packages,

      COALESCE(need.forecast_packages, 0) AS forecast_packages,

      GREATEST(
        0,
        COALESCE(need.forecast_packages, 0) + bi.alert_quantity - bi.stock_quantity
      ) AS suggested_packages,

      COALESCE(wi.stock_quantity, 0) AS warehouse_stock_base,

      FLOOR(
        COALESCE(wi.stock_quantity, 0) / NULLIF(p.package_size_in_base_unit, 0)
      ) AS warehouse_available_packages

    FROM BranchInventory bi
    JOIN InventoryProduct p ON p.ProductID = bi.ProductID

    LEFT JOIN WarehouseInventory wi
      ON wi.WarehouseID = %s AND wi.ProductID = bi.ProductID

    LEFT JOIN (
      SELECT
        ing.ProductID,
        CEIL(
          (
            (SUM(ti.Quantity * ing.qty_required) / %s) * %s
          ) / NULLIF(ip.package_size_in_base_unit, 0)
        ) AS forecast_packages
      FROM POSTransaction t
      JOIN TransactionItem ti ON ti.TransactionID = t.TransactionID
      JOIN MenuItemIngredient ing ON ing.MenuItemID = ti.MenuItemID
      JOIN InventoryProduct ip ON ip.ProductID = ing.ProductID
      WHERE t.BranchID = %s
        AND t.order_datetime >= %s AND t.order_datetime < %s
        AND (%s = '' OR t.transaction_status = %s)
      GROUP BY ing.ProductID, ip.package_size_in_base_unit
    ) need ON need.ProductID = bi.ProductID

    WHERE bi.BranchID = %s
    ORDER BY suggested_packages DESC, p.pname;
    """

    cur.execute(sql, (warehouse_id, days, cover_days, branch_id, start, end, status, status, branch_id))
    rows = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        "admin_purchasing_branch.html",
        branch_id=branch_id,
        warehouse_id=warehouse_id,
        days=days,
        cover_days=cover_days,
        status=status,
        rows=rows
    )

@admin_bp.post("/purchasing/branch/transfer")
def branch_transfer_from_warehouse():
    branch_id = int(request.form.get("branch_id"))
    warehouse_id = int(request.form.get("warehouse_id"))

    product_ids = request.form.getlist("product_id")
    qty_packages_list = request.form.getlist("qty_packages")

    requested = []
    for pid, q in zip(product_ids, qty_packages_list):
        q = int(q or 0)
        if q > 0:
            requested.append((int(pid), q))

    if not requested:
        flash("No quantities > 0 to transfer.", "warning")
        return redirect(url_for("admin.purchasing_branch", branch_id=branch_id, warehouse_id=warehouse_id))

    conn = get_conn()
    conn.start_transaction()
    cur = conn.cursor(dictionary=True)
    cur2 = conn.cursor()

    try:
        pids = [pid for pid, _ in requested]
        placeholders = ",".join(["%s"] * len(pids))

        # Get pack sizes and warehouse stock (base units)
        cur.execute(f"""
            SELECT p.ProductID, p.pname, p.unit_of_measure, p.package_size_in_base_unit,
                   COALESCE(wi.stock_quantity, 0) AS warehouse_stock_base
            FROM InventoryProduct p
            LEFT JOIN WarehouseInventory wi
              ON wi.WarehouseID = %s AND wi.ProductID = p.ProductID
            WHERE p.ProductID IN ({placeholders})
        """, [warehouse_id] + pids)

        info_rows = cur.fetchall()
        info = {r["ProductID"]: r for r in info_rows}

        # Validate availability in warehouse (base units)
        for pid, qty_packages in requested:
            if pid not in info:
                raise ValueError(f"ProductID {pid} does not exist.")

            pack = info[pid]["package_size_in_base_unit"]
            if not pack or float(pack) <= 0:
                raise ValueError(f"Invalid pack size for ProductID {pid}.")

            needed_base = int(qty_packages * float(pack))
            available_base = int(info[pid]["warehouse_stock_base"] or 0)

            if available_base < needed_base:
                pname = info[pid]["pname"]
                raise ValueError(
                    f"Insufficient warehouse stock for {pname} (ProductID {pid}). "
                    f"Needed {needed_base} base units, available {available_base}."
                )

        # Create StockTransfer as PENDING so it shows in POS Transfers tab
        cur2.execute("""
            INSERT INTO StockTransfer (WarehouseID, BranchID, TransferDateTime, transfer_status)
            VALUES (%s, %s, NOW(), 'Pending')
        """, (warehouse_id, branch_id))
        transfer_id = cur2.lastrowid

        for pid, qty_packages in requested:
            pack = float(info[pid]["package_size_in_base_unit"])
            qty_base = int(qty_packages * pack)

            # Ensure WarehouseInventory row exists
            cur2.execute("""
                INSERT INTO WarehouseInventory (WarehouseID, ProductID, stock_quantity, incoming_quantity, alert_quantity)
                VALUES (%s, %s, 0, 0, 1)
                ON DUPLICATE KEY UPDATE WarehouseID = WarehouseID
            """, (warehouse_id, pid))

            # Decrement warehouse stock (base units) NOW (POS accept does not touch warehouse)
            cur2.execute("""
                UPDATE WarehouseInventory
                SET stock_quantity = stock_quantity - %s
                WHERE WarehouseID = %s AND ProductID = %s
            """, (qty_base, warehouse_id, pid))

            # Insert transfer item quantity as PACKAGES (POS expects packages)
            cur2.execute("""
                INSERT INTO StockTransferItem (TransferID, ProductID, quantity)
                VALUES (%s, %s, %s)
            """, (transfer_id, pid, qty_packages))

            # Log warehouse adjustment with a short reason (fits VARCHAR(60))
            reason_wh = f"To B{branch_id} T{transfer_id}"[:60]
            cur2.execute("""
                INSERT INTO WarehouseStockAdjustment (WarehouseID, ProductID, qty_change, adjustment_datetime, reason)
                VALUES (%s, %s, %s, NOW(), %s)
            """, (warehouse_id, pid, -qty_base, reason_wh))

        conn.commit()
        flash(f"Transfer #{transfer_id} created as Pending. Accept it in POS → Transfers.", "success")
        return redirect(url_for("admin.purchasing_branch", branch_id=branch_id, warehouse_id=warehouse_id))

    except Exception as e:
        conn.rollback()
        flash(str(e), "danger")
        return redirect(url_for("admin.purchasing_branch", branch_id=branch_id, warehouse_id=warehouse_id))

    finally:
        cur2.close()
        cur.close()
        conn.close()



