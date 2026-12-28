# Experiment 2: Eve inside the bank

Run on 2026-12-28 in the bank's own containers, on a Windows 11 laptop with Docker Desktop. All customers and payments are made up.

## Goal

HTTPS protects the line between a customer and the bank's front door. This experiment looks at the two lines behind it: from the front door (Nginx) to the app, and from the app to the database. What can an attacker read who has already got into that inner network? And what changes once both lines are locked?

## What we did

1. **Listened to the open lines.** [listen.py](../../quantum-lab/listen.py) plays the attacker, Eve. Her container shares the app's network card, where both lines end. She only listens.
2. **Locked both lines** with TLS 1.3. The app and the database each got a certificate from our test CA, and their callers check it before they send anything.
3. **Listened again**, while a customer signed in, sent money and downloaded a statement.
4. **Tried to get in the wrong way:** over an open line, with old or weak encryption, and with a fake app and a fake database in between.
5. **Measured the accounts page** with open lines, with locked lines and with a post-quantum key exchange.

## Results

### What Eve reads

| Line | Open | Locked |
|---|---|---|
| Front door to app | The username, password, phone code and login token, and every page | Nothing she can use |
| App to database | Names, balances, payments and the password's Argon2id hash | Nothing she can use |

Even on a locked line, she still sees when someone visits and how much data moves.

Two things never showed up, not even on the open lines. The app encrypts the secret of the customer's phone before it stores it. And the database passwords never travel, because SCRAM proves a password without sending it.

### Who gets in

| Attempt | Result |
|---|---|
| Talk to the database over an open line | Refused: `no pg_hba.conf entry for host ..., no encryption` |
| Talk to it with TLS 1.2, or with 128-bit AES | Refused |
| Put a fake database in between | The app hangs up before it sends a name or a password: `certificate verify failed` |
| Put a fake app in between | Nginx hangs up: `upstream SSL certificate verify error` |

### What the locks cost

| Lines | Accounts page (median) |
|---|---|
| Open | 10.1 ms |
| Locked, with X25519 | 13.4 ms |
| Locked, with X25519MLKEM768 | 13.8 ms |

Each number is the average of two rounds of 150 visits. For now, every page opens a new connection to the app and another one to the database, so it pays for two handshakes. Phase 5 looks at reusing connections.

## What it means for QSafe Bank

- **Inner lines are easy to forget.** Our own list of ten crypto layers had the line to the database, but not the one from Nginx to the app. The inventory in Phase 2 has to cover every line, not only the one that customers see.
- **Harvest now, decrypt later applies inside too.** Both lines agree on their key with X25519, which Shor's algorithm breaks. If Eve records them today, a large enough quantum computer could show her the passwords and balances years later.
- **The upgrade is one setting.** `x-tls-groups` in [compose.yaml](../../compose.yaml) sets the key exchange for every line. In a trial with X25519MLKEM768 in first place, both inner lines switched to it. Phase 4 makes that change for good.

## How to repeat it

Start the bank, let Eve listen, and sign in as a customer at https://qsafe.localhost. Ctrl+C stops her.

```powershell
docker compose up -d --wait
docker compose run --rm eve
```

This repeats the locked half. The open lines are gone since Step 1.8.
