# QSafe Bank

A course-end project in post-quantum cryptography: a demo internet bank that shows, step by step, how a future quantum computer could break the cryptography that protects online banking today, and how to upgrade it to post-quantum cryptography (PQC).

> **Fictional bank, synthetic data.** QSafe Bank is not a real bank and is not linked to any real bank. It holds no real customer data, and every attack in this project runs only against its own containers on the local machine.

## Why it matters

- Internet banking relies on RSA and elliptic-curve cryptography: ECDHE to agree session keys in TLS, and RSA or ECDSA signatures for certificates and login tokens.
- Shor's algorithm, run on a large enough quantum computer, breaks all of these. Grover's algorithm only weakens symmetric ciphers, so AES-256 stays safe.
- **Harvest now, decrypt later:** an attacker can record encrypted traffic today and decrypt it once such a computer exists. Banking data that must stay secret for years is already at risk.
- NIST published the first PQC standards in August 2024: [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) (ML-KEM, for key exchange), [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) (ML-DSA, for signatures) and [FIPS 205](https://csrc.nist.gov/pubs/fips/205/final) (SLH-DSA, for signatures). Its transition report, [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final) (October 2026), sets the timeline for retiring RSA and elliptic-curve cryptography.

## Plan

| Phase | What happens | Status |
|---|---|---|
| 0. Setup | Tools, repository and a [first PQC experiment](docs/experiments/01-pqc-basics-with-openssl.md) | Done |
| 1. Classical bank | Build the bank with FastAPI, PostgreSQL and Nginx, lock every line with TLS, and [see what an eavesdropper gets](docs/experiments/02-eve-inside-the-bank.md) | In progress |
| 2. Crypto inventory | Find every place the bank uses cryptography (a CBOM) and model the threats | Planned |
| 3. Quantum attack lab | Shor's algorithm on a simulator, resource estimates and a harvest-now-decrypt-later demo | Planned |
| 4. PQC upgrade | Hybrid post-quantum TLS and tokens (ML-KEM, ML-DSA) through a crypto-agility layer | Planned |
| 5. Re-attack and benchmark | Show the attacks fail and measure the performance cost | Planned |
| 6. Package | Report, slides, a live demo and a recorded demo video | Planned |

## Honest scope

No quantum computer today can break RSA-2048 or elliptic-curve keys. A 2025 estimate by [Gidney](https://arxiv.org/abs/2505.15917) puts RSA-2048 at under a million noisy qubits running for under a week, far beyond current machines. So the attack lab relies on three kinds of evidence:

1. **Shor's algorithm on a simulator**, against toy-sized numbers such as 15 and 21.
2. **Resource estimates** for real key sizes.
3. **A harvest-now-decrypt-later demo**, where an "oracle" plays the part of a future quantum computer.

The deliberately weak "toy" crypto profile exists only for these demos and is off by default.

## Tech stack

Python 3.12 · FastAPI · PostgreSQL · Nginx with OpenSSL 3.5+ · Docker Compose · Qiskit (Aer simulator) · Wireshark · Locust

## Project map

Folders are added as each phase starts.

```text
qsafe-bank/
├── bank/          Phase 1: the FastAPI banking app (its crypto-agility layer arrives in Phase 4)
├── db/            Phase 1: the database's lock and list of who may come in, and its encrypted backups
├── nginx/         Phase 1: the TLS front door
├── pki/           Phase 1: our test certificate authority, the recipes for our keys and certificates, and a TLS check
├── inventory/     Phase 2: crypto inventory (CBOM) and threat model
├── quantum-lab/   Phase 3: Shor on a simulator, estimates, harvest-now-decrypt-later demo (so far: a listening tool)
├── benchmarks/    Phase 5: performance tests and results
└── docs/          Experiments, report, diagrams and slides
```

## Security rules for this repository

- **No secrets in Git.** Passwords and keys are made on each computer during setup and kept in the `secrets/` folder, which Git ignores (see [.gitignore](.gitignore)). Database backups never go into Git either, not even encrypted ones.
- **Synthetic data only.** No real names, accounts or bank details.
- **Local attacks only.** Attacks target only this project's own containers.

## License

[MIT](LICENSE)
