# Free Borrowed Residential Exits via Cloudflare

An AI-agent skill for users who cannot reach the global internet directly: operate Cloudflare's free Pages platform and public residential IP pools by region to build free backup proxy nodes, verified by real dialling and labelled honestly by measured exit quality.

- `SKILL.md` — the full method: two-gate pool screening (identity plus risk record), Worker pitfalls, one-deployment discipline, account isolation, free-tier limits, verification, drift tracking and maintenance.
- `skill.yaml` — skill descriptor.
- `scripts/tunnel_verify.py` — manual WebSocket + VLESS verification helper (generate_204 and exit trace).

Borrowed exits are strangers' machines. Treat these nodes as backups only, keep sensitive traffic off them, and keep a paid line as primary.
