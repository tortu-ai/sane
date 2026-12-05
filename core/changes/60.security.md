New passwords, at sign-up and when changed, are refused when they are on a bundled list of
common passwords (422 `password_too_common`): the 39,329 entries of 8 or more characters
among the 100,000 most common in SecLists' `xato-net-10-million-passwords-100000.txt` (MIT),
compared without regard to case. `docs/SECURITY.md` now proposes time frames for fixing
vulnerable dependencies (critical 7 days, high 30, medium 90, low at the next routine
update). ASVS L1: V6.2.2, V6.2.3, V6.2.4 and V15.1.1 are met, and the profile picture upload
is assessed under V5.
