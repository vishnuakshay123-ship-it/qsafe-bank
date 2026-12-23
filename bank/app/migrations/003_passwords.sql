-- Sign-in, first half: a place for each customer's password hash, never the password itself.
-- NULL means the customer has no password yet, so nobody can sign in as them.
-- The app may already read this table, and app/set_password.py fills it in as the owner.

ALTER TABLE customers ADD COLUMN password_hash text;
