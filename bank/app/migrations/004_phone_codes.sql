-- Sign-in, second half: codes from the customer's phone, and a limit on wrong tries.

ALTER TABLE customers
    ADD COLUMN phone_secret   bytea,                       -- encrypted, see app/codes.py. NULL: no phone paired yet
    ADD COLUMN last_code_step bigint  NOT NULL DEFAULT 0,  -- the last code used, so no code works twice
    ADD COLUMN wrong_tries    integer NOT NULL DEFAULT 0,  -- wrong sign-ins in a row
    ADD COLUMN last_try_at    timestamptz;

-- The app may change these three columns and nothing else. Passwords and phones stay out of its reach.
GRANT UPDATE (last_code_step, wrong_tries, last_try_at) ON customers TO qsafe_app;
