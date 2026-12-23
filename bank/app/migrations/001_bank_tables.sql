-- The bank's first tables: customers, their accounts, and every movement of money.
-- app/migrate.py runs each file in this folder once, in order, as the database's owner.

CREATE TABLE customers (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username   text NOT NULL UNIQUE,
    full_name  text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE accounts (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id    bigint NOT NULL REFERENCES customers (id),
    account_number text NOT NULL UNIQUE,
    name           text NOT NULL,
    opened_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX accounts_by_customer ON accounts (customer_id);

-- One row for each movement of money, in US dollars and cents.
-- "numeric" is exact. Never use floating point for money: there, 0.1 + 0.2 is not 0.3.
CREATE TABLE transactions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id  bigint NOT NULL REFERENCES accounts (id),
    amount      numeric(14, 2) NOT NULL CHECK (amount <> 0),   -- plus is money in, minus is money out
    description text NOT NULL,
    booked_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX transactions_by_account ON transactions (account_id, booked_at DESC);

-- The app's own login may only read. Each later step grants just the rights it needs.
GRANT SELECT ON customers, accounts, transactions TO qsafe_app;
