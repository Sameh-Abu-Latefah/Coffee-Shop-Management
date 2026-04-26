USE COFFEESHOP;

INSERT INTO Warehouse (Address, Capacity) VALUES
('Main Warehouse', 10000);

INSERT INTO Branch (Address, PhoneNumber, ManagerEmployeeID) VALUES
('Ramallah - Main St', '0590000000', NULL),
('Nablus - City Center', '0591111111', NULL);

INSERT INTO Employee (ManagerID, ename, Duty, Salary, PrimaryPhoneNumber) VALUES
(NULL, 'Ahmad Saleh', 'Manager', 3500.00, '0592222222'),
(NULL, 'Lina Hasan', 'Cashier', 2200.00, '0593333333');

INSERT INTO InventoryProduct (pname, storing_way, unit_of_measure, package_size_in_base_unit, unit_cost) VALUES
('Coffee Beans 1kg', 'Shelfed', 'g', 1000.00, 80.00),
('Milk 1L', 'Refrigerated', 'ml', 1000.00, 6.00);

INSERT INTO MenuItem (iname, Price, Available) VALUES
('Small Latte', 12.00, TRUE),
('Medium Latte', 14.00, TRUE);
