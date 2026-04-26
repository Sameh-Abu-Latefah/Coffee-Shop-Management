from flask import Blueprint,render_template,request,redirect,url_for,session,flash
from db import fetch_all,fetch_one,execute

pos_bp=Blueprint("pos",__name__,template_folder="templates")


# Fixed categories (as you requested)
ORDERED_CATEGORIES=["Hot Drinks","Iced Drinks","Mojitos","Smoothies","Pastries"]


def _require_pos_context():
    """Ensure branch + employee are selected (setup done)."""
    if "branch_id" not in session or "employee_id" not in session:
        return redirect(url_for("pos.setup"))
    return None


def _money(x):
    try:
        return float(x or 0)
    except Exception:
        return 0.0


@pos_bp.get("/setup")
def setup():
    branches=fetch_all("SELECT BranchID,Address FROM Branch ORDER BY BranchID")
    employees=fetch_all("SELECT EmployeeID,ename FROM Employee ORDER BY EmployeeID")
    return render_template("pos/setup.html",branches=branches,employees=employees)


@pos_bp.post("/setup")
def setup_post():
    branch_id=request.form.get("BranchID")
    employee_id=request.form.get("EmployeeID")
    if not branch_id or not employee_id:
        flash("Please choose branch and employee.","warning")
        return redirect(url_for("pos.setup"))

    session["branch_id"]=int(branch_id)
    session["employee_id"]=int(employee_id)
    return redirect(url_for("pos.home"))


@pos_bp.get("/")
def home():
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]
    employee_id=session["employee_id"]
    active_tab=request.args.get("tab","newtx")  # newtx / opentx / openpkgs / customers

    branch=fetch_one("SELECT BranchID,Address FROM Branch WHERE BranchID=%s",(branch_id,))
    employee=fetch_one("SELECT EmployeeID,ename FROM Employee WHERE EmployeeID=%s",(employee_id,))

    available_tables=fetch_all(
        """
        SELECT TableID,Capacity
        FROM CafeTable
        WHERE BranchID=%s AND table_status='Available'
        ORDER BY TableID
        """,
        (branch_id,),
    )

    open_transactions=fetch_all(
        """
        (
        SELECT
            t.TransactionID,
            t.order_datetime,
            t.order_type,
            t.TableID,
            SUM(i.Quantity * m.Price) AS total
        FROM POSTransaction t
        JOIN TransactionItem i ON i.TransactionID=t.TransactionID
        JOIN MenuItem m ON m.MenuItemID=i.MenuItemID
        WHERE t.BranchID=%s
            AND t.transaction_status='Open'
        GROUP BY t.TransactionID,t.order_datetime,t.order_type,t.TableID
        )
        UNION 
        (
        SELECT
            t.TransactionID,
            t.order_datetime,
            t.order_type,
            t.TableID,
            0 AS total
        FROM POSTransaction t
        WHERE t.BranchID=%s
            AND t.transaction_status='Open'
            AND NOT EXISTS (
            SELECT *
            FROM TransactionItem i
            WHERE i.TransactionID=t.TransactionID
            )
        )
        ORDER BY TransactionID DESC;

        """,
        (branch_id,branch_id))

    branch_products=fetch_all(
        """
        SELECT bi.ProductID,p.pname,p.storing_way,bi.stock_quantity,bi.alert_quantity
        FROM BranchInventory bi
        JOIN InventoryProduct p ON p.ProductID=bi.ProductID
        WHERE bi.BranchID=%s
        ORDER BY p.pname
        """,
        (branch_id,),
    )

    customers=fetch_all(
        """
        SELECT CustomerID,cname,PrimaryPhoneNumber,Points
        FROM Customer
        ORDER BY CustomerID
        """
    )

    pending_transfers = fetch_all(
        """
        SELECT
            st.TransferID,
            st.TransferDateTime,
            st.transfer_status,
            w.Address AS warehouse_address,
            SUM(si.quantity) AS total_packages
        FROM StockTransfer st
        JOIN Warehouse w ON w.WarehouseID = st.WarehouseID
        JOIN StockTransferItem si ON si.TransferID = st.TransferID
        WHERE st.BranchID = %s
          AND st.transfer_status IN ('Pending','Requested')
        GROUP BY st.TransferID, st.TransferDateTime, st.transfer_status, w.Address
        ORDER BY st.TransferDateTime DESC, st.TransferID DESC
        """,
        (branch_id,)
    )


    return render_template(
        "pos/home.html",
        branch=branch,
        employee=employee,
        available_tables=available_tables,
        open_transactions=open_transactions,
        branch_products=branch_products,
        customers=customers,
        pending_transfers=pending_transfers, 
        active_tab=active_tab,
    )



@pos_bp.post("/customers/add")
def customers_add():
    need=_require_pos_context()
    if need:
        return need

    name=(request.form.get("cname") or "").strip()
    phone=(request.form.get("PrimaryPhoneNumber") or "").strip()

    if not name or not phone:
        flash("Customer name and phone are required.","warning")
        return redirect(url_for("pos.home",tab="customers"))

    execute(
        "INSERT INTO Customer (cname,PrimaryPhoneNumber,Points) VALUES (%s,%s,0)",
        (name,phone),
    )
    flash("Customer added.","success")
    return redirect(url_for("pos.home",tab="customers"))


@pos_bp.post("/transaction/new")
def transaction_new():
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]
    employee_id=session["employee_id"]

    order_type=request.form.get("order_type")
    customer_id=request.form.get("CustomerID") or None
    table_id=request.form.get("TableID") or None

    if order_type not in ("DineIn","Takeaway"):
        order_type="Takeaway"

    # Takeaway=>table must be NULL
    if order_type=="Takeaway":
        table_id=None

    # Create transaction
    tx_id=execute(
        """
        INSERT INTO POSTransaction
        (BranchID,EmployeeID,CustomerID,TableID,order_datetime,transaction_status,order_type)
        VALUES (%s,%s,%s,%s,NOW(),'Open',%s)
        """,
        (branch_id,employee_id,customer_id,table_id,order_type),
        return_lastrowid=True
    )


    # Occupy table for dine-in
    if table_id:
        execute(
            "UPDATE CafeTable SET table_status='Occupied' WHERE TableID=%s AND BranchID=%s",
            (table_id,branch_id),
        )

    return redirect(url_for("pos.transaction_view",transaction_id=tx_id))


@pos_bp.get("/transaction/<int:transaction_id>")
def transaction_view(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one(
        """
(
  SELECT
    t.*,
    b.Address AS branch_address,
    e.ename AS employee_name,
    c.cname AS customer_name,
    c.Points AS customer_points
  FROM POSTransaction t,Branch b,Employee e,Customer c
  WHERE b.BranchID=t.BranchID
    AND e.EmployeeID=t.EmployeeID
    AND c.CustomerID=t.CustomerID
    AND t.TransactionID=%s
    AND t.BranchID=%s
)
UNION
(
  SELECT
    t.*,
    b.Address AS branch_address,
    e.ename AS employee_name,
    NULL AS customer_name,
    NULL AS customer_points
  FROM POSTransaction t,Branch b,Employee e
  WHERE b.BranchID=t.BranchID
    AND e.EmployeeID=t.EmployeeID
    AND t.CustomerID IS NULL
    AND t.TransactionID=%s
    AND t.BranchID=%s
)

        """,
        (transaction_id,branch_id,transaction_id,branch_id),
    )
    if not tx:
        flash("Transaction not found.","danger")
        return redirect(url_for("pos.home"))

    items=fetch_all(
        """
        SELECT i.TransactionID,i.MenuItemID,i.Quantity,
               m.iname,m.Price,m.category,
               (i.Quantity * m.Price) AS line_total
        FROM TransactionItem i
        JOIN MenuItem m ON m.MenuItemID=i.MenuItemID
        WHERE i.TransactionID=%s
        ORDER BY m.category,m.iname
        """,
        (transaction_id,),
    )

    total=sum(_money(r["line_total"]) for r in items)

    can_edit=(tx["transaction_status"]=="Open")

    # Menu items grouped by your fixed categories
    menu=fetch_all(
        """
        SELECT MenuItemID,iname,Price,category
        FROM MenuItem
        WHERE Available=TRUE
        ORDER BY category,iname
        """
    )

    menu_by_cat={cat: [] for cat in ORDERED_CATEGORIES}
    for m in menu:
        cat=m.get("category") or "Hot Drinks"
        if cat not in menu_by_cat:
            # ignore "Other" etc in POS screen,keep UI tight
            continue
        menu_by_cat[cat].append(m)

    # Redeem options
    # Redeem options (drinks only: exclude Pastries)
    customer_points=tx.get("customer_points") or 0
    redeemable_items=items # can modify this to put items that shouldnt increase customer's points when bought like water
    can_redeem=(
        (tx.get("CustomerID") is not None)
        and (customer_points>=10)
        and (len(redeemable_items)>0)
        and can_edit
    )


    return render_template(
        "pos/transaction_panels.html",
        tx=tx,
        items=items,
        total=total,
        ordered_categories=ORDERED_CATEGORIES,
        menu_by_cat=menu_by_cat,
        can_edit=can_edit,
        can_redeem=can_redeem,
        customer_points=customer_points,
        redeemable_items=redeemable_items,#<-- add this
    )



@pos_bp.post("/transaction/<int:transaction_id>/add-item")
def transaction_add_item(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one("SELECT transaction_status FROM POSTransaction WHERE TransactionID=%s AND BranchID=%s",
                   (transaction_id,branch_id))
    if not tx or tx["transaction_status"]!="Open":
        flash("Cannot edit this transaction.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    menu_item_id=int(request.form.get("MenuItemID"))

    existing=fetch_one(
        "SELECT Quantity FROM TransactionItem WHERE TransactionID=%s AND MenuItemID=%s",
        (transaction_id,menu_item_id),
    )
    if existing:
        execute(
            "UPDATE TransactionItem SET Quantity=Quantity+1 WHERE TransactionID=%s AND MenuItemID=%s",
            (transaction_id,menu_item_id),
        )
    else:
        execute(
            "INSERT INTO TransactionItem (TransactionID,MenuItemID,Quantity) VALUES (%s,%s,1)",
            (transaction_id,menu_item_id),
        )

    return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))


@pos_bp.post("/transaction/<int:transaction_id>/update-item")
def transaction_update_item(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one("SELECT transaction_status FROM POSTransaction WHERE TransactionID=%s AND BranchID=%s",
                   (transaction_id,branch_id))
    if not tx or tx["transaction_status"]!="Open":
        flash("Cannot edit this transaction.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    menu_item_id=int(request.form.get("MenuItemID"))
    qty=int(request.form.get("Quantity") or 0)

    if qty<=0:
        execute(
            "DELETE FROM TransactionItem WHERE TransactionID=%s AND MenuItemID=%s",
            (transaction_id,menu_item_id),
        )
    else:
        execute(
            "UPDATE TransactionItem SET Quantity=%s WHERE TransactionID=%s AND MenuItemID=%s",
            (qty,transaction_id,menu_item_id),
        )

    return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))


@pos_bp.post("/transaction/<int:transaction_id>/remove-item")
def transaction_remove_item(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one("SELECT transaction_status FROM POSTransaction WHERE TransactionID=%s AND BranchID=%s",
                   (transaction_id,branch_id))
    if not tx or tx["transaction_status"]!="Open":
        flash("Cannot edit this transaction.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    menu_item_id=int(request.form.get("MenuItemID"))
    execute(
        "DELETE FROM TransactionItem WHERE TransactionID=%s AND MenuItemID=%s",
        (transaction_id,menu_item_id),
    )
    return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))


@pos_bp.post("/transaction/<int:transaction_id>/pay")
def transaction_pay(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one(
        """
        SELECT TransactionID,BranchID,CustomerID,TableID,transaction_status
        FROM POSTransaction
        WHERE TransactionID=%s AND BranchID=%s
        """,
        (transaction_id,branch_id),
    )
    if not tx or tx["transaction_status"]!="Open":
        flash("This transaction is not open.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    # Include category so we can restrict redeem to drinks (not Pastries)
    items=fetch_all(
        """
        SELECT i.MenuItemID,i.Quantity,m.Price,m.category,m.iname
        FROM TransactionItem i
        JOIN MenuItem m ON m.MenuItemID=i.MenuItemID
        WHERE i.TransactionID=%s
        """,
        (transaction_id,),
    )
    if not items:
        flash("Cannot pay an empty transaction.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    payment_method=request.form.get("payment_method")
    if payment_method not in ("Cash","Card"):
        payment_method="Cash"

    total=sum(_money(r["Quantity"]) * _money(r["Price"]) for r in items)
    total_qty=sum(int(r["Quantity"]) for r in items)

    customer_id=tx["CustomerID"]
    redeem_use=request.form.get("redeem_use_points")=="1"

    amount_charged=total

    #=====Points / Redeem Logic=====
    if customer_id is not None:
        cust=fetch_one("SELECT Points FROM Customer WHERE CustomerID=%s",(customer_id,))
        current_points=int(cust["Points"]) if cust else 0

        # Redeem multiple drinks: 10 points per free drink (exclude Pastries)
        redeem_qty_total=0
        redeem_discount=0.0

        if redeem_use:
            # Only redeem drinks (non-Pastries)
            for it in items:
                if it.get("category")=="Pastries":
                    continue  # not redeemable

                mid=int(it["MenuItemID"])
                max_qty=int(it["Quantity"])
                key=f"redeem_qty_{mid}"
                rq=int(request.form.get(key) or 0)

                if rq<0:
                    rq=0
                if rq>max_qty:
                    rq=max_qty

                if rq>0:
                    redeem_qty_total +=rq
                    redeem_discount +=rq * _money(it["Price"])

            points_needed=redeem_qty_total * 10

            if redeem_qty_total>0:
                if current_points>=points_needed:
                    amount_charged=max(total - redeem_discount,0.0)
                    current_points -=points_needed
                else:
                    flash(
                        f"Not enough points. Need {points_needed} points but customer has {current_points}.",
                        "warning",
                    )
                    redeem_qty_total=0
                    redeem_discount=0.0
                    amount_charged=total

        # Earn points: +1 per item,BUT exclude the items paid by points
        # (free drinks do NOT earn points)
        points_earned=total_qty - redeem_qty_total
        if points_earned<0:
            points_earned=0

        current_points +=points_earned
        execute("UPDATE Customer SET Points=%s WHERE CustomerID=%s",(current_points,customer_id))

    # Mark transaction as paid
    execute(
        """
        UPDATE POSTransaction
        SET transaction_status='Paid',
            payment_method=%s,
            paid_amount=%s,
            paid_datetime=NOW()
        WHERE TransactionID=%s AND BranchID=%s
        """,
        (payment_method,amount_charged,transaction_id,branch_id),
    )

    # Free table if dine-in
    if tx["TableID"] is not None:
        execute(
            "UPDATE CafeTable SET table_status='Available' WHERE TableID=%s AND BranchID=%s",
            (tx["TableID"],branch_id),
        )

    flash("Payment saved.","success")
    return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))



@pos_bp.post("/transaction/<int:transaction_id>/cancel")
def transaction_cancel(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one(
        "SELECT TableID,transaction_status FROM POSTransaction WHERE TransactionID=%s AND BranchID=%s",
        (transaction_id,branch_id),
    )
    if not tx:
        flash("Transaction not found.","danger")
        return redirect(url_for("pos.home"))

    if tx["transaction_status"]!="Open":
        flash("Only Open transactions can be cancelled.","warning")
        return redirect(url_for("pos.transaction_view",transaction_id=transaction_id))

    execute("DELETE FROM TransactionItem WHERE TransactionID=%s",(transaction_id,))
    execute(
        """
        UPDATE POSTransaction
        SET transaction_status='Cancelled',
            payment_method=NULL,
            paid_amount=NULL,
            paid_datetime=NULL
        WHERE TransactionID=%s AND BranchID=%s
        """,
        (transaction_id,branch_id),
    )

    if tx["TableID"] is not None:
        execute(
            "UPDATE CafeTable SET table_status='Available' WHERE TableID=%s AND BranchID=%s",
            (tx["TableID"],branch_id),
        )

    flash("Transaction cancelled.","info")
    return redirect(url_for("pos.home",tab="opentx"))


@pos_bp.post("/open-package")
def open_package():
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]
    product_id=int(request.form.get("ProductID"))
    qty=int(request.form.get("qty") or 1)
    if qty<1:
        qty=1

    row=fetch_one(
        "SELECT stock_quantity FROM BranchInventory WHERE BranchID=%s AND ProductID=%s",
        (branch_id,product_id),
    )
    if not row:
        flash("Product not found in BranchInventory.","danger")
        return redirect(url_for("pos.home",tab="openpkgs"))

    current_stock=int(row["stock_quantity"])
    if current_stock<qty:
        flash("Not enough packages in stock.","warning")
        return redirect(url_for("pos.home",tab="openpkgs"))

    execute(
        "UPDATE BranchInventory SET stock_quantity=stock_quantity-%s WHERE BranchID=%s AND ProductID=%s",
        (qty,branch_id,product_id),
    )
    execute(
        """
        INSERT INTO BranchStockAdjustment
        (BranchID,ProductID,qty_change,adjustment_datetime,reason)
        VALUES (%s,%s,%s,NOW(),'Opened Package')
        """,
        (branch_id,product_id,-qty),
    )

    flash("Package opened (stock decremented).","success")
    return redirect(url_for("pos.home",tab="openpkgs"))


@pos_bp.get("/receipt/<int:transaction_id>")
def receipt(transaction_id: int):
    need=_require_pos_context()
    if need:
        return need

    branch_id=session["branch_id"]

    tx=fetch_one(
        """
        (
        SELECT t.*,
                b.Address AS branch_address,
                e.ename AS employee_name,
                c.cname AS customer_name,
                c.Points AS customer_points
        FROM POSTransaction t
        JOIN Branch b ON b.BranchID = t.BranchID
        JOIN Employee e ON e.EmployeeID = t.EmployeeID
        JOIN Customer c ON c.CustomerID = t.CustomerID
        WHERE t.TransactionID = %s
            AND t.BranchID = %s
        )
        UNION
        (
        SELECT t.*,
                b.Address AS branch_address,
                e.ename AS employee_name,
                NULL AS customer_name,
                NULL AS customer_points
        FROM POSTransaction t
        JOIN Branch b ON b.BranchID = t.BranchID
        JOIN Employee e ON e.EmployeeID = t.EmployeeID
        WHERE t.CustomerID IS NULL
            AND t.TransactionID = %s
            AND t.BranchID = %s
        );

        """,
        (transaction_id,branch_id),
    )
    if not tx:
        flash("Receipt not found.","danger")
        return redirect(url_for("pos.home"))

    items=fetch_all(
        """
        SELECT i.MenuItemID,i.Quantity,m.iname,m.Price,
               (i.Quantity * m.Price) AS line_total
        FROM TransactionItem i
        JOIN MenuItem m ON m.MenuItemID=i.MenuItemID
        WHERE i.TransactionID=%s
        """,
        (transaction_id,),
    )

    total=sum(_money(r["line_total"]) for r in items)
    return render_template("pos/receipt.html",tx=tx,items=items,total=total)

@pos_bp.get("/transfers/<int:transfer_id>")
def transfer_view(transfer_id: int):
    need = _require_pos_context()
    if need:
        return need

    branch_id = session["branch_id"]

    tr = fetch_one(
        """
        SELECT st.TransferID, st.TransferDateTime, st.transfer_status,
               st.WarehouseID, w.Address AS warehouse_address
        FROM StockTransfer st, Warehouse w
        WHERE st.WarehouseID = w.WarehouseID
          AND st.BranchID = %s
          AND st.TransferID = %s
        """,
        (branch_id, transfer_id),
    )
    if not tr:
        flash("Transfer not found.", "danger")
        return redirect(url_for("pos.home", tab="transfers"))

    items = fetch_all(
        """
        SELECT si.ProductID, p.pname, p.storing_way, si.quantity
        FROM StockTransferItem si, InventoryProduct p
        WHERE si.ProductID = p.ProductID
          AND si.TransferID = %s
        ORDER BY p.pname
        """,
        (transfer_id,),
    )

    total_qty = sum(int(it["quantity"]) for it in items) if items else 0
    can_accept = (tr["transfer_status"] == "Pending")

    return render_template(
        "pos/transfer_view.html",
        tr=tr,
        items=items,
        total_qty=total_qty,
        can_accept=can_accept,
    )


@pos_bp.post("/transfers/<int:transfer_id>/accept")
def transfer_accept(transfer_id: int):
    need = _require_pos_context()
    if need:
        return need

    branch_id = session["branch_id"]

    tr = fetch_one(
        """
        SELECT TransferID, WarehouseID, BranchID, transfer_status
        FROM StockTransfer
        WHERE TransferID = %s AND BranchID = %s
        """,
        (transfer_id, branch_id),
    )
    if not tr:
        flash("Transfer not found.", "danger")
        return redirect(url_for("pos.home", tab="transfers"))

    if tr["transfer_status"] != "Pending":
        flash("Only Pending transfers can be accepted.", "warning")
        return redirect(url_for("pos.transfer_view", transfer_id=transfer_id))

    items = fetch_all(
        "SELECT ProductID, quantity FROM StockTransferItem WHERE TransferID=%s",
        (transfer_id,),
    )
    if not items:
        flash("Transfer has no items.", "warning")
        return redirect(url_for("pos.transfer_view", transfer_id=transfer_id))

    # Apply stock increases into BranchInventory (packages)
    for it in items:
        pid = int(it["ProductID"])
        qty = int(it["quantity"])

        row = fetch_one(
            "SELECT stock_quantity FROM BranchInventory WHERE BranchID=%s AND ProductID=%s",
            (branch_id, pid),
        )
        if not row:
            # create row if not exists
            execute(
                """
                INSERT INTO BranchInventory (BranchID, ProductID, stock_quantity, alert_quantity)
                VALUES (%s, %s, 0, 1)
                """,
                (branch_id, pid),
            )

        execute(
            """
            UPDATE BranchInventory
            SET stock_quantity = stock_quantity + %s
            WHERE BranchID=%s AND ProductID=%s
            """,
            (qty, branch_id, pid),
        )

        execute(
            """
            INSERT INTO BranchStockAdjustment
            (BranchID, ProductID, qty_change, adjustment_datetime, reason)
            VALUES (%s, %s, %s, NOW(), %s)
            """,
            (branch_id, pid, qty, f"Transfer #{transfer_id} received"),
        )

    # Mark transfer completed
    execute(
        """
        UPDATE StockTransfer
        SET transfer_status='Completed'
        WHERE TransferID=%s AND BranchID=%s AND transfer_status='Pending'
        """,
        (transfer_id, branch_id),
    )

    flash(f"Transfer #{transfer_id} accepted. Branch stock updated.", "success")
    return redirect(url_for("pos.home", tab="transfers"))
