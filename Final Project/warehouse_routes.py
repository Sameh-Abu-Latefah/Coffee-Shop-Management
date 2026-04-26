from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import fetch_all, fetch_one, execute

warehouse_bp = Blueprint("warehouse", __name__, template_folder="templates")


# If your DB enum is not updated yet, keep both possibilities:
REQUESTED_STATUSES = ("Requested", "Pending")  # admin-created request may be "Pending" in older schema
DISPATCHABLE_STATUS = "Requested"             # recommended
IN_TRANSIT_STATUS = "Pending"
PO_PENDING_STATUS = "Pending"
PO_RECEIVED_STATUS = "Received"


def _require_wh():
    if "warehouse_id" not in session:
        return redirect(url_for("warehouse.setup"))
    return None


@warehouse_bp.get("/setup")
def setup():
    warehouses = fetch_all("SELECT WarehouseID, Address FROM Warehouse ORDER BY WarehouseID")
    return render_template("warehouse/setup.html", warehouses=warehouses)


@warehouse_bp.post("/setup")
def setup_post():
    wid = request.form.get("WarehouseID")
    if not wid:
        flash("Please select a warehouse.", "warning")
        return redirect(url_for("warehouse.setup"))
    session["warehouse_id"] = int(wid)
    return redirect(url_for("warehouse.home"))


@warehouse_bp.get("/")
def home():
    need = _require_wh()
    if need:
        return need

    wid = session["warehouse_id"]
    active_tab = request.args.get("tab", "transfers")  # transfers / po / stock

    wh = fetch_one("SELECT WarehouseID, Address FROM Warehouse WHERE WarehouseID=%s", (wid,))

    # ---- Transfers created by Admin (Warehouse must Dispatch) ----
    # Dispatchable: status Requested (or Pending if your old enum used Pending as the initial state)
    transfer_requests = fetch_all(
        """
        SELECT
            st.TransferID,
            st.TransferDateTime,
            st.transfer_status,
            st.BranchID,
            b.Address AS branch_address,
            (SELECT SUM(si.quantity) FROM StockTransferItem si WHERE si.TransferID = st.TransferID) AS total_qty
        FROM StockTransfer st, Branch b
        WHERE st.BranchID = b.BranchID
          AND st.WarehouseID = %s
          AND st.transfer_status IN ('Requested','Pending')
        ORDER BY st.TransferID DESC
        """,
        (wid,),
    )

    # In-transit (already dispatched by warehouse, waiting branch)
    transfers_pending_branch = fetch_all(
        """
        SELECT
            st.TransferID,
            st.TransferDateTime,
            st.transfer_status,
            st.BranchID,
            b.Address AS branch_address,
            (SELECT SUM(si.quantity) FROM StockTransferItem si WHERE si.TransferID = st.TransferID) AS total_qty
        FROM StockTransfer st, Branch b
        WHERE st.BranchID = b.BranchID
          AND st.WarehouseID = %s
          AND st.transfer_status = 'Pending'
        ORDER BY st.TransferID DESC
        """,
        (wid,),
    )

    # ---- Purchase Orders created by Admin (Warehouse must Receive) ----
    po_pending = fetch_all(
        """
        SELECT
            po.PO_ID,
            po.OrderDateTime,
            po.order_status,
            s.sname,
            (SELECT SUM(poi.quantity) FROM PurchaseOrderItem poi WHERE poi.PO_ID = po.PO_ID) AS total_qty
        FROM PurchaseOrder po, Supplier s
        WHERE po.SupplierID = s.SupplierID
          AND po.WarehouseID = %s
          AND po.order_status = 'Pending'
        ORDER BY po.PO_ID DESC
        """,
        (wid,),
    )

    # ---- Warehouse Stock (3rd option) ----
    stock_rows = fetch_all(
        """
        SELECT
            wi.ProductID,
            p.pname,
            p.storing_way,
            wi.stock_quantity,
            wi.alert_quantity,
            (wi.stock_quantity <= wi.alert_quantity) AS is_low
        FROM WarehouseInventory wi, InventoryProduct p
        WHERE wi.ProductID = p.ProductID
          AND wi.WarehouseID = %s
        ORDER BY p.pname
        """,
        (wid,),
    )
    low_count = sum(1 for r in stock_rows if int(r.get("is_low") or 0) == 1)

    return render_template(
        "warehouse/home.html",
        wh=wh,
        active_tab=active_tab,
        transfer_requests=transfer_requests,
        transfers_pending_branch=transfers_pending_branch,
        po_pending=po_pending,
        stock_rows=stock_rows,
        low_count=low_count,
    )


# =========================
# Purchase Orders (Receive)
# =========================

@warehouse_bp.get("/po/<int:po_id>")
def po_view(po_id: int):
    need = _require_wh()
    if need:
        return need

    wid = session["warehouse_id"]

    po = fetch_one(
        """
        SELECT po.PO_ID, po.OrderDateTime, po.order_status, s.sname
        FROM PurchaseOrder po, Supplier s
        WHERE po.SupplierID = s.SupplierID
          AND po.WarehouseID = %s
          AND po.PO_ID = %s
        """,
        (wid, po_id),
    )
    if not po:
        flash("Purchase Order not found.", "danger")
        return redirect(url_for("warehouse.home", tab="po"))

    items = fetch_all(
        """
        SELECT poi.ProductID, p.pname, p.storing_way, poi.quantity
        FROM PurchaseOrderItem poi, InventoryProduct p
        WHERE poi.ProductID = p.ProductID
          AND poi.PO_ID = %s
        ORDER BY p.pname
        """,
        (po_id,),
    )

    total_qty = sum(int(it["quantity"]) for it in items) if items else 0
    return render_template("warehouse/po_view.html", po=po, items=items, total_qty=total_qty)


@warehouse_bp.post("/po/<int:po_id>/receive")
def po_receive(po_id: int):
    need = _require_wh()
    if need:
        return need

    wid = session["warehouse_id"]

    po = fetch_one(
        "SELECT PO_ID, order_status FROM PurchaseOrder WHERE PO_ID=%s AND WarehouseID=%s",
        (po_id, wid),
    )
    if not po:
        flash("Purchase Order not found.", "danger")
        return redirect(url_for("warehouse.home", tab="po"))

    if po["order_status"] != PO_PENDING_STATUS:
        flash("Only Pending POs can be received.", "warning")
        return redirect(url_for("warehouse.po_view", po_id=po_id))

    items = fetch_all(
        "SELECT ProductID, quantity FROM PurchaseOrderItem WHERE PO_ID=%s",
        (po_id,),
    )
    if not items:
        flash("Cannot receive an empty PO.", "warning")
        return redirect(url_for("warehouse.po_view", po_id=po_id))

    # Apply stock increases
    for it in items:
        pid = int(it["ProductID"])
        qty = int(it["quantity"])

        row = fetch_one(
            "SELECT stock_quantity FROM WarehouseInventory WHERE WarehouseID=%s AND ProductID=%s",
            (wid, pid),
        )
        if not row:
            execute(
                "INSERT INTO WarehouseInventory (WarehouseID, ProductID, stock_quantity, alert_quantity) VALUES (%s,%s,0,1)",
                (wid, pid),
            )

        execute(
            "UPDATE WarehouseInventory SET stock_quantity = stock_quantity + %s WHERE WarehouseID=%s AND ProductID=%s",
            (qty, wid, pid),
        )

        execute(
            """
            INSERT INTO WarehouseStockAdjustment
            (WarehouseID, ProductID, qty_change, adjustment_datetime, reason)
            VALUES (%s, %s, %s, NOW(), %s)
            """,
            (wid, pid, qty, f"PO #{po_id} received"),
        )

    execute(
        "UPDATE PurchaseOrder SET order_status=%s WHERE PO_ID=%s AND WarehouseID=%s",
        (PO_RECEIVED_STATUS, po_id, wid),
    )

    flash(f"PO #{po_id} received and stock updated.", "success")
    return redirect(url_for("warehouse.home", tab="po"))


# =========================
# Transfers (Dispatch)
# =========================

@warehouse_bp.get("/transfer/<int:transfer_id>")
def transfer_view(transfer_id: int):
    need = _require_wh()
    if need:
        return need

    wid = session["warehouse_id"]

    tr = fetch_one(
        """
        SELECT st.TransferID, st.TransferDateTime, st.transfer_status, st.BranchID,
               b.Address AS branch_address
        FROM StockTransfer st, Branch b
        WHERE st.BranchID = b.BranchID
          AND st.WarehouseID = %s
          AND st.TransferID = %s
        """,
        (wid, transfer_id),
    )
    if not tr:
        flash("Transfer not found.", "danger")
        return redirect(url_for("warehouse.home", tab="transfers"))

    items = fetch_all(
        """
        SELECT si.ProductID, p.pname, p.storing_way, si.quantity,
               (SELECT wi.stock_quantity
                FROM WarehouseInventory wi
                WHERE wi.WarehouseID = %s AND wi.ProductID = si.ProductID) AS warehouse_stock
        FROM StockTransferItem si, InventoryProduct p
        WHERE si.ProductID = p.ProductID
          AND si.TransferID = %s
        ORDER BY p.pname
        """,
        (wid, transfer_id),
    )

    total_qty = sum(int(it["quantity"]) for it in items) if items else 0
    return render_template("warehouse/transfer_view.html", tr=tr, items=items, total_qty=total_qty)


@warehouse_bp.post("/transfer/<int:transfer_id>/dispatch")
def transfer_dispatch(transfer_id: int):
    need = _require_wh()
    if need:
        return need

    wid = session["warehouse_id"]

    tr = fetch_one(
        "SELECT TransferID, BranchID, transfer_status FROM StockTransfer WHERE TransferID=%s AND WarehouseID=%s",
        (transfer_id, wid),
    )
    if not tr:
        flash("Transfer not found.", "danger")
        return redirect(url_for("warehouse.home", tab="transfers"))

    # Only dispatch if admin-requested. If your DB still uses 'Pending' as request, allow it.
    if tr["transfer_status"] not in ("Requested", "Pending"):
        flash("This transfer cannot be dispatched in its current status.", "warning")
        return redirect(url_for("warehouse.transfer_view", transfer_id=transfer_id))

    items = fetch_all(
        "SELECT ProductID, quantity FROM StockTransferItem WHERE TransferID=%s",
        (transfer_id,),
    )
    if not items:
        flash("Cannot dispatch an empty transfer.", "warning")
        return redirect(url_for("warehouse.transfer_view", transfer_id=transfer_id))

    # Validate stock first (no partial dispatch)
    for it in items:
        pid = int(it["ProductID"])
        qty = int(it["quantity"])

        row = fetch_one(
            "SELECT stock_quantity FROM WarehouseInventory WHERE WarehouseID=%s AND ProductID=%s",
            (wid, pid),
        )
        current_stock = int(row["stock_quantity"]) if row else 0
        if current_stock < qty:
            pname = fetch_one("SELECT pname FROM InventoryProduct WHERE ProductID=%s", (pid,))
            flash(f"Not enough stock for {pname['pname'] if pname else pid}. Have {current_stock}, need {qty}.", "danger")
            return redirect(url_for("warehouse.transfer_view", transfer_id=transfer_id))

    # Apply stock decreases
    for it in items:
        pid = int(it["ProductID"])
        qty = int(it["quantity"])

        execute(
            "UPDATE WarehouseInventory SET stock_quantity = stock_quantity - %s WHERE WarehouseID=%s AND ProductID=%s",
            (qty, wid, pid),
        )
        execute(
            """
            INSERT INTO WarehouseStockAdjustment
            (WarehouseID, ProductID, qty_change, adjustment_datetime, reason)
            VALUES (%s, %s, %s, NOW(), %s)
            """,
            (wid, pid, -qty, f"Transfer #{transfer_id} dispatched"),
        )

    # Now waiting for branch confirmation
    execute(
        "UPDATE StockTransfer SET transfer_status=%s WHERE TransferID=%s AND WarehouseID=%s",
        (IN_TRANSIT_STATUS, transfer_id, wid),
    )

    flash(f"Transfer #{transfer_id} dispatched. Waiting for branch completion.", "success")
    return redirect(url_for("warehouse.home", tab="transfers"))
