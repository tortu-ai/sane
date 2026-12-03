"""Connections Hub — Fernet-encrypted credential storage.

Every external service credential Sane handles (Google OAuth tokens, GitHub
PATs, WordPress API keys, LLM keys, cloud storage credentials, custom API
keys) lives in this module's ``connections`` table, encrypted at rest with
Fernet and a master key held in the ``CONNECTIONS_MASTER_KEY`` environment
variable.

Credentials are decrypted only at use time and never logged. See
architecture doc §4 Connections Hub and §Security Baseline.
"""
