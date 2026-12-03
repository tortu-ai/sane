**No sign-in method skips the second step:** for a user with two-step on,
password, magic link, Google and Microsoft each leave a pending session that
signs nobody in until a code is accepted. Codes are refused once their time
step was used, attempts are rate limited per IP (`RATE_LIMIT_TWO_STEP`) and
per user, and turning on, turning off, new recovery codes, using one and a
failed second step are audited.
