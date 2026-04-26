CREATE DATABASE IF NOT EXISTS COFFEESHOP;
USE COFFEESHOP;
Drop database coffeeshop;

CREATE TABLE IF NOT EXISTS Employee(
	EmployeeID INT AUTO_INCREMENT PRIMARY KEY,
	ManagerID INT NULL,
	ename VARCHAR(100) NOT NULL,
	Duty VARCHAR(50) NOT NULL,
	Salary DECIMAL(10,2) NOT NULL,
	PrimaryPhoneNumber VARCHAR(20) NOT NULL,
	FOREIGN KEY (ManagerID) REFERENCES Employee(EmployeeID)
);

CREATE TABLE IF NOT EXISTS Warehouse(
	WarehouseID INT AUTO_INCREMENT PRIMARY KEY,
	Address VARCHAR(200) NOT NULL,
	Capacity INT NULL
);

CREATE TABLE IF NOT EXISTS Supplier(
	SupplierID INT AUTO_INCREMENT PRIMARY KEY,
	sname VARCHAR(100) NOT NULL,
	PhoneNumber VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS Customer (
	CustomerID INT AUTO_INCREMENT PRIMARY KEY,
	cname VARCHAR(100) NOT NULL,
	PrimaryPhoneNumber VARCHAR(20) NOT NULL,
	Points INT NOT NULL DEFAULT 0,
	CHECK (Points >= 0)
);

CREATE TABLE IF NOT EXISTS MenuItem(
	MenuItemID INT AUTO_INCREMENT PRIMARY KEY,
	iname VARCHAR(120) NOT NULL,
	Price DECIMAL(4,2) NOT NULL,
	Available BOOLEAN NOT NULL DEFAULT TRUE,
    category ENUM('Hot Drinks','Iced Drinks','Mojitos','Smoothies','Pastries','Other')
);

CREATE TABLE IF NOT EXISTS InventoryProduct(
	ProductID INT AUTO_INCREMENT PRIMARY KEY,
	pname VARCHAR(100) NOT NULL,
	storing_way ENUM('Refrigerated','Frozen','Shelfed') NOT NULL,
	unit_of_measure ENUM('g','ml','pcs') NOT NULL,
	package_size_in_base_unit DECIMAL(7,2) NOT NULL,
	unit_cost DECIMAL(6,2) NOT NULL,
	CHECK (package_size_in_base_unit>0),
	CHECK (unit_cost>0)
);


CREATE TABLE IF NOT EXISTS Branch(
	BranchID INT AUTO_INCREMENT PRIMARY KEY,
	Address VARCHAR(200) NOT NULL,
	PhoneNumber VARCHAR(20) NOT NULL,
	ManagerEmployeeID INT NULL,
	FOREIGN KEY (ManagerEmployeeID) REFERENCES Employee(EmployeeID)
);

CREATE TABLE IF NOT EXISTS CafeTable (
	TableID INT AUTO_INCREMENT PRIMARY KEY,
	BranchID INT NOT NULL,
	Capacity INT NOT NULL,
	table_status ENUM('Available','Occupied','Reserved','OutOfService') NOT NULL DEFAULT 'Available',
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID),
	CHECK (Capacity > 0)
);

CREATE TABLE IF NOT EXISTS Shifts(
	ShiftID INT AUTO_INCREMENT PRIMARY KEY,
	EmployeeID INT NOT NULL,
	BranchID INT NOT NULL,
	ShiftDay ENUM('Mon','Tue','Wed','Thu','Fri','Sat','Sun') NOT NULL,
	StartTime TIME NOT NULL,
	EndTime TIME NOT NULL,
	FOREIGN KEY (EmployeeID) REFERENCES Employee(EmployeeID),
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID),
	CHECK (StartTime<EndTime)
);



CREATE TABLE IF NOT EXISTS SupplierProduct (
	SupplierID INT NOT NULL,
	ProductID  INT NOT NULL,
	LastCost DECIMAL(6,2) NULL,
	LeadTimeDays INT NULL,
	PRIMARY KEY (SupplierID, ProductID),
	FOREIGN KEY (SupplierID) REFERENCES Supplier(SupplierID),
	FOREIGN KEY (ProductID)  REFERENCES InventoryProduct(ProductID)
);




CREATE TABLE IF NOT EXISTS  POSTransaction (
	TransactionID INT AUTO_INCREMENT PRIMARY KEY,
	BranchID INT NOT NULL,
	EmployeeID INT NOT NULL,
	CustomerID INT NULL,
	TableID INT NULL,
	order_datetime DATETIME NOT NULL,
	transaction_status ENUM('Open','Paid','Cancelled') NOT NULL DEFAULT 'Open',
	order_type ENUM('DineIn','Takeaway') NOT NULL,
	payment_method ENUM('Cash','Card') NULL,
	paid_amount DECIMAL(10,2) NULL,
	paid_datetime DATETIME NULL,
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID),
	FOREIGN KEY (EmployeeID) REFERENCES Employee(EmployeeID),
	FOREIGN KEY (CustomerID) REFERENCES Customer(CustomerID),
	FOREIGN KEY (TableID) REFERENCES CafeTable(TableID)
);

CREATE TABLE IF NOT EXISTS TransactionItem (
	TransactionID INT NOT NULL,
	MenuItemID INT NOT NULL,
	Quantity INT NOT NULL,
	PRIMARY KEY (TransactionID, MenuItemID),
	FOREIGN KEY (TransactionID) REFERENCES PosTransaction(TransactionID),
	FOREIGN KEY (MenuItemID) REFERENCES MenuItem(MenuItemID),
	CHECK (Quantity > 0)
);


CREATE TABLE IF NOT EXISTS BranchInventory(
	BranchID INT NOT NULL,
	ProductID INT NOT NULL,
	stock_quantity INT NOT NULL default 0,
	alert_quantity INT NOT NULL default 1,
	PRIMARY KEY (BranchID,ProductID),
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS WarehouseInventory (
	WarehouseID INT NOT NULL,
	ProductID INT NOT NULL,
	stock_quantity INT NOT NULL default 0,
	alert_quantity INT NOT NULL default 1,
    incoming_quantity INT NOT NULL DEFAULT 0,
	PRIMARY KEY (WarehouseID, ProductID),
	FOREIGN KEY (WarehouseID) REFERENCES Warehouse(WarehouseID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS MenuItemIngredient (
	MenuItemID INT NOT NULL,
	ProductID INT NOT NULL,
	qty_required DECIMAL(5,2) NOT NULL,
	PRIMARY KEY (MenuItemID, ProductID),
	FOREIGN KEY (MenuItemID) REFERENCES MenuItem(MenuItemID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS StockTransfer (
	TransferID INT AUTO_INCREMENT PRIMARY KEY,
	WarehouseID INT NOT NULL,
	BranchID INT NOT NULL,
	TransferDateTime DATETIME NOT NULL,
	transfer_status ENUM('Pending','Completed','Cancelled') DEFAULT 'Completed',
	FOREIGN KEY (WarehouseID) REFERENCES Warehouse(WarehouseID),
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID)
);

CREATE TABLE IF NOT EXISTS StockTransferItem (
	TransferID INT NOT NULL,
	ProductID INT NOT NULL,
	quantity INT NOT NULL,
	PRIMARY KEY (TransferID, ProductID),
	FOREIGN KEY (TransferID) REFERENCES StockTransfer(TransferID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS PurchaseOrder (
	PO_ID INT AUTO_INCREMENT PRIMARY KEY,
	SupplierID INT NOT NULL,
	WarehouseID INT NOT NULL,
	OrderDateTime DATETIME NOT NULL,
	order_status ENUM('Pending','Received','Cancelled') DEFAULT 'Pending',
	FOREIGN KEY (SupplierID) REFERENCES Supplier(SupplierID),
	FOREIGN KEY (WarehouseID) REFERENCES Warehouse(WarehouseID)
);

CREATE TABLE IF NOT EXISTS PurchaseOrderItem (
	PO_ID INT NOT NULL,
	ProductID INT NOT NULL,
	quantity INT NOT NULL,
	UnitCost DECIMAL(10,2) NOT NULL,
	PRIMARY KEY (PO_ID, ProductID),
	FOREIGN KEY (PO_ID) REFERENCES PurchaseOrder(PO_ID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS BranchStockAdjustment (
	BranchAdjustmentID INT AUTO_INCREMENT PRIMARY KEY,
	BranchID INT NOT NULL,
	ProductID INT NOT NULL,
	qty_change INT NOT NULL,
	adjustment_datetime DATETIME NOT NULL,
	reason VARCHAR(30) NOT NULL,
	FOREIGN KEY (BranchID) REFERENCES Branch(BranchID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

CREATE TABLE IF NOT EXISTS WarehouseStockAdjustment (
	WarehouseAdjustmentID INT AUTO_INCREMENT PRIMARY KEY,
	WarehouseID INT NOT NULL,
	ProductID INT NOT NULL,
	qty_change INT NOT NULL,
	adjustment_datetime DATETIME NOT NULL,
	reason VARCHAR(60) NOT NULL,
	FOREIGN KEY (WarehouseID) REFERENCES Warehouse(WarehouseID),
	FOREIGN KEY (ProductID) REFERENCES InventoryProduct(ProductID)
);

SHOW TABLES;
