"""Theme engine — DB-backed themes with runtime token injection.

Themes store LCH + shadcn tokens as a JSON document. Exactly one theme
per operator is marked ``is_active``. The frontend fetches that active
theme at load and applies the tokens as CSS custom properties without a
rebuild.
"""
