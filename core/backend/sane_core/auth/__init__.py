"""Sane authentication module.

Session-based auth per architecture doc §1 Auth:
- Passwords: Argon2id via pwdlib (old bcrypt hashes upgraded at login)
- Sessions: `secrets.token_hex(32)` raw; SHA-256 stored in DB
- Cookies: httpOnly, SameSite=Lax, Secure in production
- No JWT for local auth — sessions are auditable and instantly revocable

SSO (JWT issuance for Tier 1 satellites) lives in :mod:`sane_core.auth.sso` and
ships in Phase 2. This module covers local user auth only.
"""
