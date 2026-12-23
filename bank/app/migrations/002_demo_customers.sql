-- Made-up customers for the demo. Nobody here is real, and the account numbers
-- follow no real bank's format. Dates count back from the day this file runs.

INSERT INTO customers (username, full_name) VALUES
    ('sara', 'Sara Demo'),
    ('omar', 'Omar Demo');

INSERT INTO accounts (customer_id, account_number, name)
SELECT customers.id, new.account_number, new.name
FROM customers
JOIN (VALUES
    ('sara', 'QSB-1001', 'Current account'),
    ('sara', 'QSB-1002', 'Savings account'),
    ('omar', 'QSB-2002', 'Current account')
) AS new (username, account_number, name) USING (username);

INSERT INTO transactions (account_id, amount, description, booked_at)
SELECT accounts.id, new.amount, new.description, now() - new.days_ago * interval '1 day'
FROM accounts
JOIN (VALUES
    ('QSB-1001',   850.00, 'Opening deposit',       30),
    ('QSB-1001',  2400.00, 'Salary, Demo Company',  25),
    ('QSB-1001',  -780.00, 'Rent',                  24),
    ('QSB-1001',  -300.00, 'To savings, QSB-1002',  20),
    ('QSB-1001',   -64.35, 'Groceries',             16),
    ('QSB-1001',   -42.10, 'Electricity bill',      13),
    ('QSB-1001',   -18.50, 'Fuel',                  10),
    ('QSB-1001',   -23.75, 'Restaurant',             6),
    ('QSB-1001',   -15.00, 'Phone bill',             4),
    ('QSB-1001',    -4.20, 'Coffee shop',            1),
    ('QSB-1002',  5000.00, 'Opening deposit',       30),
    ('QSB-1002',   300.00, 'From QSB-1001',         20),
    ('QSB-2002',   600.00, 'Opening deposit',       28),
    ('QSB-2002',  1950.00, 'Salary, Demo Company',  25),
    ('QSB-2002',  -690.00, 'Rent',                  23),
    ('QSB-2002',   -58.90, 'Groceries',              9)
) AS new (account_number, amount, description, days_ago) USING (account_number)
ORDER BY new.days_ago DESC, accounts.account_number;
