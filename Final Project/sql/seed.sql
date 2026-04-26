SELECT 1;

USE COFFEESHOP;

INSERT INTO Warehouse (Address, Capacity) VALUES
('Main Warehouse', 10000);

INSERT INTO Branch (Address, PhoneNumber, ManagerEmployeeID) VALUES
('Ramallah - Main St', '0590000000', NULL),
('Nablus - City Center', '0591111111', NULL);

INSERT INTO Employee (ManagerID, ename, Duty, Salary, PrimaryPhoneNumber) VALUES
(NULL, 'Ahmad Saleh', 'Manager', 3500.00, '0592222222'),
(NULL, 'Lina Hasan', 'Cashier', 2200.00, '0593333333');


INSERT INTO MenuItem (iname, Price, Available, Category) VALUES
('Small Latte', 12.00, TRUE),
('Medium Latte', 14.00, TRUE, );

ALTER TABLE MenuItem ADD COLUMN category ENUM('Hot Drinks','Iced Drinks','Mojitos','Smoothies','Pastries','Other')
NOT NULL Default 'Other';

Delete from MenuItem ;
Select * from MenuItem;
 
 DELETE FROM MenuItemIngredient;
DELETE FROM TransactionItem;

INSERT INTO MenuItem (iname, Price, Available, category) VALUES
-- Hot Drinks
('Small Espresso', 8.00, 1, 'Hot Drinks'),
('Double Espresso', 10.00, 1, 'Hot Drinks'),
('Small Latte', 12.00, 1, 'Hot Drinks'),
('Medium Latte', 14.00, 1, 'Hot Drinks'),
('Cappuccino', 13.00, 1, 'Hot Drinks'),

-- Iced Drinks
('Iced Americano', 13.00, 1, 'Iced Drinks'),
('Iced Latte', 15.00, 1, 'Iced Drinks'),
('Iced Mocha', 16.00, 1, 'Iced Drinks'),

-- Mojitos
('Mint Mojito', 15.00, 1, 'Mojitos'),
('Blueberry Mojito', 17.00, 1, 'Mojitos'),
('Strawberry Mojito', 17.00, 1, 'Mojitos'),

-- Smoothies
('Mango Smoothie', 18.00, 1, 'Smoothies'),
('Strawberry Smoothie', 18.00, 1, 'Smoothies'),
('Mixed Berry Smoothie', 19.00, 1, 'Smoothies'),

-- Pastries
('Croissant', 9.00, 1, 'Pastries'),
('Chocolate Muffin', 10.00, 1, 'Pastries'),
('Cheesecake Slice', 14.00, 1, 'Pastries');

select * from postransaction;
select * from customer;
delete from inventoryproduct;
delete from branchinventory;
select * from inventoryproduct;
select * from branchinventory;
ALTER TABLE inventoryproduct AUTO_INCREMENT = 1;

INSERT INTO InventoryProduct (pname, storing_way, unit_of_measure, package_size_in_base_unit, unit_cost) VALUES
('Coffee','Shelfed','g',1000.00,50.00),
('Milk','Refrigerated','ml',1500.00, 10.00),
('Soda','Shelfed','pcs',1.00,2.00),
('Strawberry Syrup','Shelfed','ml',1000.00,20.00),
('Mint Syrup','Shelfed','ml',1000.00,20.00),
('Blueberry Syrup','Shelfed','ml',1000.00,20.00),
('Hot Cups','Shelfed','pcs',25.00,10.00),
('Plastic Cups','Shelfed','pcs',25.00,15.00);

INSERT INTO BranchInventory (BranchID, ProductID, stock_quantity, alert_quantity) VALUES
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Coffee'),            8, 3),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Milk'),              10, 5),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Soda'),              24, 8),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Strawberry Syrup'),   4, 1),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Mint Syrup'),         4, 1),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Blueberry Syrup'),    4, 1),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Hot Cups'),          12, 4),
(1, (SELECT ProductID FROM InventoryProduct WHERE pname='Plastic Cups'),      10, 3);

delete from customer;


ALTER TABLE StockTransfer
  MODIFY transfer_status ENUM('Requested','Pending','Completed','Cancelled')
  NOT NULL DEFAULT 'Requested';
  
  
  -- 1) Suppliers
INSERT INTO Supplier (sname, PhoneNumber) VALUES
('Al-Quds Coffee Supplies', '0599000001'),
('Nablus Beans Co',         '0599000002'),
('Ramallah Dairy & Food',   '0599000003'),
('Pal Roasters',            '0599000004'),
('Fresh Cups & Tools',      '0599000005');


-- 2) Warehouse
INSERT INTO Warehouse (Address, Capacity) VALUES
('Main Warehouse', 10000);

-- 3) Employees
INSERT INTO Employee (ManagerID, ename, Duty, Salary, PrimaryPhoneNumber) VALUES
(NULL, 'Ahmad Saleh', 'Manager', 3500.00, '0592222222'),
(1,    'Lina Hasan',  'Cashier', 2200.00, '0593333333');

-- 4) Branches
INSERT INTO Branch (Address, PhoneNumber, ManagerEmployeeID) VALUES
('Ramallah - Main St', '0590000000', 1),
('Nablus - City Center','0591111111', 1);

-- 5) Customers
INSERT INTO Customer (cname, PrimaryPhoneNumber, Points) VALUES
('Omar', '0594444444', 10),
('Sara', '0595555555', 25);

-- 6) Inventory Products
INSERT INTO InventoryProduct (pname, storing_way, unit_of_measure, package_size_in_base_unit, unit_cost) VALUES
('Coffee',      'Shelfed',      'g',   1000, 55.00),
('Milk',              'Refrigerated', 'ml',  1000,  8.50),
('Sugar',             'Shelfed',      'g',   1000,  4.00),
('Blueberry Syrup',   'Shelfed',      'ml',  1000, 18.00),
('Mint Syrup',        'Shelfed',      'ml',  1000, 18.00),
('Hot Cups',          'Shelfed',      'pcs',  100,  0.30),
('Plastic Cups',      'Shelfed',      'pcs',  100,  0.25),
('Soda',              'Shelfed',      'pcs',   24,  1.20),
('Strawberry Syrup',  'Shelfed',      'ml',  1000, 18.00);

-- 7) SupplierProduct mapping (كل Product له مورد واحد)
-- NOTE: عدّل SupplierID إذا بدك، بس المهم كل Product مرتبط
INSERT INTO SupplierProduct (SupplierID, ProductID, LastCost, LeadTimeDays) VALUES
(4, 1, 55.00, 7),   -- Coffee Beans -> Pal Roasters
(3, 2,  8.50, 2),   -- Milk -> Ramallah Dairy & Food
(1, 3,  4.00, 5),   -- Sugar -> Al-Quds Coffee Supplies
(1, 4, 18.00, 5),   -- Blueberry Syrup -> Al-Quds Coffee Supplies
(1, 5, 18.00, 5),   -- Mint Syrup -> Al-Quds Coffee Supplies
(5, 6,  0.30, 3),   -- Hot Cups -> Fresh Cups & Tools
(5, 7,  0.25, 3),   -- Plastic Cups -> Fresh Cups & Tools
(2, 8,  1.20, 4),   -- Soda -> Nablus Beans Co (مثال)
(1, 9, 18.00, 5);   -- Strawberry Syrup -> Al-Quds Coffee Supplies

-- 8) WarehouseInventory (WarehouseID=1) + incoming_quantity (لو العمود موجود عندك)
-- إذا جدولك فيه incoming_quantity لازم يكون موجود. إذا مش موجود، احكيلي وبعطيك ALTER.
INSERT INTO WarehouseInventory (WarehouseID, ProductID, stock_quantity, incoming_quantity, alert_quantity) VALUES
(1, 1, 30000, 0, 8000),  -- Coffee Beans (g)
(1, 2, 40000, 0, 12000), -- Milk (ml)
(1, 3, 15000, 0, 5000),  -- Sugar (g)
(1, 4, 20000, 0, 5000),  -- Blueberry Syrup (ml)
(1, 5, 20000, 0, 5000),  -- Mint Syrup (ml)
(1, 6, 2000,  0, 500),   -- Hot Cups (pcs)
(1, 7, 1500,  0, 400),   -- Plastic Cups (pcs)
(1, 8, 200,   0, 50),    -- Soda (pcs)
(1, 9, 20000, 0, 5000);  -- Strawberry Syrup (ml)

-- 9) BranchInventory (BranchID=1) - عشان صفحة Branch replenishment تشتغل
INSERT INTO BranchInventory (BranchID, ProductID, stock_quantity, alert_quantity) VALUES
(1, 1, 5000, 1500),
(1, 2, 8000, 2500),
(1, 3, 2000,  800),
(1, 6, 300,   150),
(1, 7, 200,   120);

-- 10) Menu Items
INSERT INTO MenuItem (iname, Price, Available) VALUES
('Small Latte', 12.00, TRUE),
('Medium Latte',14.00, TRUE),
('Iced Latte',  15.00, TRUE);

-- 11) MenuItemIngredient (استهلاك مواد لكل مشروب)
-- Small Latte: 18g coffee, 200ml milk, 10g sugar
INSERT INTO MenuItemIngredient (MenuItemID, ProductID, qty_required) VALUES
(1, 1, 18),   -- coffee
(1, 2, 200),  -- milk
(1, 3, 10);   -- sugar

-- Medium Latte: 22g coffee, 250ml milk, 12g sugar
INSERT INTO MenuItemIngredient (MenuItemID, ProductID, qty_required) VALUES
(2, 1, 22),
(2, 2, 250),
(2, 3, 12);

-- Iced Latte: 20g coffee, 220ml milk, 12g sugar + 1 plastic cup
INSERT INTO MenuItemIngredient (MenuItemID, ProductID, qty_required) VALUES
(3, 1, 20),
(3, 2, 220),
(3, 3, 12),
(3, 7, 1);


-- تأكيد سريع
SELECT 'Suppliers' AS t, COUNT(*) c FROM Supplier
UNION ALL SELECT 'Products', COUNT(*) FROM InventoryProduct
UNION ALL SELECT 'SupplierProduct', COUNT(*) FROM SupplierProduct
UNION ALL SELECT 'WarehouseInventory', COUNT(*) FROM WarehouseInventory;

DELETE FROM MenuItemIngredient;
DELETE FROM BranchInventory    ;  
DELETE FROM WarehouseInventory  ;
DELETE FROM StockTransferItem   ;
DELETE FROM PurchaseOrderItem   ;
delete from Supplierproduct;
DELETE FROM BranchStockAdjustment ;
DELETE FROM WarehouseStockAdjustment; 

	DELETE FROM InventoryProduct;

SELECT WarehouseID FROM COFFEESHOP.Warehouse;
SELECT ProductID, pname FROM COFFEESHOP.InventoryProduct ORDER BY ProductID;
SELECT ProductID FROM COFFEESHOP.WarehouseInventory ORDER BY ProductID;


delete from branchinventory;

