-- Sending money. The app signs every transfer (crypto layer 7), see app/transfers.py.

CREATE TABLE transfers (
    id           uuid PRIMARY KEY,         -- given when the form is shown, so sending the form twice sends the money once
    from_account text NOT NULL REFERENCES accounts (account_number),
    to_account   text NOT NULL REFERENCES accounts (account_number),
    amount       numeric(14, 2) NOT NULL CHECK (amount > 0),
    note         text NOT NULL,
    made_at      timestamptz NOT NULL,
    signature    bytea NOT NULL            -- the bank's signature over everything above
);

-- Each transfer makes two entries in the ledger: the money going out, and the same money coming in.
ALTER TABLE transactions ADD COLUMN transfer_id uuid REFERENCES transfers (id);
CREATE INDEX transactions_by_transfer ON transactions (transfer_id);

-- The only way for the app to move money. It returns 'done', or the reason why nothing happened.
CREATE FUNCTION make_transfer(
    new_id uuid, payer bigint, from_number text, to_number text,
    how_much numeric, new_note text, new_made_at timestamptz, new_signature bytea
) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER                           -- works with the owner's rights, so the app needs none on the ledger
SET search_path = public, pg_temp          -- always the real tables, never a temporary look-alike
AS $$
DECLARE
    from_id bigint;
    to_id   bigint;
    balance numeric;
BEGIN
    -- Lock the paying account. Another transfer from it waits here, so no money is spent twice.
    SELECT id INTO from_id FROM accounts
    WHERE account_number = from_number AND customer_id = payer
    FOR NO KEY UPDATE;

    SELECT id INTO to_id FROM accounts WHERE account_number = to_number;

    IF EXISTS (SELECT FROM transfers WHERE id = new_id) THEN
        RETURN 'already made';
    END IF;
    IF from_id IS NULL OR to_id IS NULL OR from_id = to_id THEN
        RETURN 'wrong account';
    END IF;

    SELECT coalesce(sum(amount), 0) INTO balance FROM transactions WHERE account_id = from_id;
    IF how_much > balance THEN
        RETURN 'not enough money';
    END IF;

    INSERT INTO transfers (id, from_account, to_account, amount, note, made_at, signature)
    VALUES (new_id, from_number, to_number, how_much, new_note, new_made_at, new_signature);

    INSERT INTO transactions (account_id, amount, description, booked_at, transfer_id) VALUES
        (from_id, -how_much, concat_ws(': ', 'To ' || to_number, nullif(new_note, '')), new_made_at, new_id),
        (to_id, how_much, concat_ws(': ', 'From ' || from_number, nullif(new_note, '')), new_made_at, new_id);
    RETURN 'done';
END
$$;

-- The app may look at transfers and call the function. It still can't write to any ledger table itself.
REVOKE EXECUTE ON FUNCTION make_transfer FROM PUBLIC;
GRANT EXECUTE ON FUNCTION make_transfer TO qsafe_app;
GRANT SELECT ON transfers TO qsafe_app;
