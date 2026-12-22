# Experiment 1: post-quantum keys, key exchange and signatures with OpenSSL

Run on 2026-12-22 with OpenSSL 3.5.6 (bundled with Git for Windows 2.54) on Windows 11, using PowerShell.

## Goal

Try NIST's post-quantum algorithms by hand before building them into QSafe Bank, and measure how much bigger they are than today's algorithms.

## What we did

1. **Key pairs:** made an ML-KEM-768 key pair (FIPS 203) and, for comparison, an X25519 key pair, which is what most TLS connections use today.
2. **Key exchange:** encapsulated a fresh secret with the ML-KEM public key, decapsulated it with the private key, and compared the two copies.
3. **Wrong key:** decapsulated the same ciphertext with an unrelated ML-KEM private key.
4. **Signatures:** signed a synthetic payment confirmation with ML-DSA-65 (FIPS 204) and verified it. Then we verified a copy with the amount changed from 250.00 to 950.00. Finally we signed the same message with ECDSA P-256 for comparison.

## Results

### Sizes, in bytes

| Item | Post-quantum | Today | Ratio |
|---|---|---|---|
| Key exchange: browser's public key | ML-KEM-768: 1,184 | X25519: 32 | 37× |
| Key exchange: server's reply | ML-KEM-768 ciphertext: 1,088 | X25519 public key: 32 | 34× |
| Shared secret | 32 | 32 | 1× |
| Signing: public key | ML-DSA-65: 1,952 | ECDSA P-256: 65 | 30× |
| Signature | ML-DSA-65: 3,309 | ECDSA P-256: 71 | about 47× |

The post-quantum sizes match the standards exactly: FIPS 203 for ML-KEM-768 and FIPS 204 for ML-DSA-65. ECDSA signatures vary by a byte or two (about 70 to 72 bytes), while ML-DSA-65 signatures are always 3,309 bytes.

### Behaviour

| Test | Result |
|---|---|
| Decapsulate with the right private key | Both copies of the secret are identical |
| Decapsulate with an unrelated ML-KEM key | No error, but a different, random-looking secret |
| Verify the ML-DSA-65 signature | `Signature Verified Successfully` |
| Verify after changing 250.00 to 950.00 | `Signature Verification Failure` |

The wrong-key result is ML-KEM's *implicit rejection* (FIPS 203). Decapsulation never reports a failure, so an attacker learns nothing from error messages. In real use the connection fails a moment later, because the two sides' keys don't match.

## What it means for QSafe Bank

- **Handshakes get bigger.** A key exchange with ML-KEM-768 sends 2,272 bytes (1,184 + 1,088) instead of X25519's 64. We'll use the hybrid X25519MLKEM768, which adds X25519's 32 bytes in each direction. Phase 5 measures what this does to speed.
- **Signed tokens don't fit easily.** A login token signed with ML-DSA-65 carries a 3,309-byte signature, but browsers only promise about 4 KB per cookie. Phase 4 has to design around this.
- **Key exchange comes first.** It's the urgent upgrade because of harvest now, decrypt later. A forged signature only helps an attacker at the moment it's used, so the browser-facing certificate stays classical for now. ML-DSA goes first where we control both ends.

## How to repeat it

Work in a folder **outside** the repository: the private keys and secrets made here must never be committed. The repository's `.gitignore` blocks `*.pem` only as a safety net. The `openssl` lines work in any shell with OpenSSL 3.5 or newer. `Set-Content`, `Format-Hex` and `Get-ChildItem` are PowerShell.

```powershell
# Key pairs
openssl genpkey -algorithm ML-KEM-768 -out mlkem768-private.pem
openssl pkey -in mlkem768-private.pem -pubout -out mlkem768-public.pem
openssl genpkey -algorithm X25519 -out x25519-private.pem
openssl pkey -in x25519-private.pem -pubout -out x25519-public.pem
openssl pkey -pubin -in mlkem768-public.pem -text -noout

# Key exchange: the server encapsulates, the browser decapsulates
openssl pkeyutl -encap -pubin -inkey mlkem768-public.pem -out ciphertext.bin -secret secret-server.bin
openssl pkeyutl -decap -inkey mlkem768-private.pem -in ciphertext.bin -secret secret-browser.bin
Format-Hex secret-server.bin; Format-Hex secret-browser.bin

# Wrong key
openssl genpkey -algorithm ML-KEM-768 -out stranger-private.pem
openssl pkeyutl -decap -inkey stranger-private.pem -in ciphertext.bin -secret secret-stranger.bin

# Signatures
Set-Content payment.txt -Value "QSafe Bank confirms: pay 250.00 from QSB-1001 to QSB-2002" -NoNewline -Encoding ascii
openssl genpkey -algorithm ML-DSA-65 -out mldsa65-private.pem
openssl pkey -in mldsa65-private.pem -pubout -out mldsa65-public.pem
openssl pkeyutl -sign -inkey mldsa65-private.pem -in payment.txt -out payment-mldsa.sig
openssl pkeyutl -verify -pubin -inkey mldsa65-public.pem -in payment.txt -sigfile payment-mldsa.sig
Set-Content payment-changed.txt -Value "QSafe Bank confirms: pay 950.00 from QSB-1001 to QSB-2002" -NoNewline -Encoding ascii
openssl pkeyutl -verify -pubin -inkey mldsa65-public.pem -in payment-changed.txt -sigfile payment-mldsa.sig
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out p256-private.pem
openssl pkeyutl -sign -rawin -digest sha256 -inkey p256-private.pem -in payment.txt -out payment-ecdsa.sig
Get-ChildItem *.sig | Select-Object Name, Length
```

## Notes

- Git for Windows ships OpenSSL at `C:\Program Files\Git\mingw64\bin\openssl.exe`, but that folder isn't on the PATH by default. We ran `Set-Alias openssl "C:\Program Files\Git\mingw64\bin\openssl.exe"` in each PowerShell window.
- OpenSSL saved each ML-KEM and ML-DSA private key with both its seed and the full private key. That's why those files are several kilobytes.
- ECDSA hashes the message first (`-rawin -digest sha256`), while ML-DSA takes the whole message itself.

## References

- [FIPS 203: ML-KEM](https://csrc.nist.gov/pubs/fips/203/final)
- [FIPS 204: ML-DSA](https://csrc.nist.gov/pubs/fips/204/final)
- [OpenSSL 3.5.0 release notes](https://github.com/openssl/openssl/releases/tag/openssl-3.5.0), the first release with ML-KEM, ML-DSA and SLH-DSA
