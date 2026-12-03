# Feature Specification: Multi-Provider Login (Auth Providers)

**Feature Branch**: `001-auth-providers`

**Created**: 2026-06-12

**Status**: Draft

**Input**: User description: "Add the default-on login methods decided for sane-core: Google sign-in, Microsoft sign-in (personal accounts only), and passwordless magic-link login delivered by email (Resend as default sender, swappable). Email+password login stays. All methods produce the same logged-in session."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Sign in with Google (Priority: P1)

A visitor on the login page clicks "Continue with Google," approves the consent screen
with their Google account, and lands in the authenticated app shell. If they have never
used this instance before, an account is created for them automatically from their
verified Google email; if an account with that email already exists, they are signed
into it.

**Why this priority**: Google is the most common identity for the operator audience;
it removes the largest signup friction and is the flagship of this feature.

**Independent Test**: Can be fully tested by completing a Google sign-in round trip on
a fresh instance and confirming the user reaches the authenticated shell with a working
session — no other provider needs to exist.

**Acceptance Scenarios**:

1. **Given** a visitor with no account, **When** they complete Google sign-in with a
   verified Google email, **Then** an account is created and they land in the
   authenticated shell.
2. **Given** an existing account for doug@example.com, **When** the owner completes
   Google sign-in using that same verified email, **Then** they are signed into the
   existing account (no duplicate is created).
3. **Given** a visitor who cancels on Google's consent screen, **When** they are
   returned to the app, **Then** they see the login page with a friendly notice and no
   session is created.

---

### User Story 2 - Sign in with a magic link (Priority: P2)

A visitor types their email address on the login page and requests a sign-in link. They
receive an email within moments, click the link, and are signed in. The link works
exactly once and only for a short period.

**Why this priority**: Passwordless email login serves everyone without a Google or
Microsoft identity and is the fallback path for all SANE apps.

**Independent Test**: Request a link for a fresh email on a test inbox, click it, and
confirm arrival in the authenticated shell; click it again and confirm rejection.

**Acceptance Scenarios**:

1. **Given** a visitor who requests a magic link, **When** the email arrives and they
   click the link within its validity window, **Then** they are signed in (account
   created on first use).
2. **Given** a magic link that was already used, **When** it is clicked again, **Then**
   sign-in is refused with a clear "link expired or used" message and an option to
   request a new one.
3. **Given** a magic link older than its validity window, **When** clicked, **Then**
   sign-in is refused with the same message.
4. **Given** a request for a magic link to any address (registered or not), **When**
   the request completes, **Then** the visitor sees the same neutral confirmation
   ("check your email") so the system never reveals whether an account exists.

---

### User Story 3 - Sign in with Microsoft (personal account) (Priority: P3)

A visitor clicks "Continue with Microsoft," signs in with a personal Microsoft account
(Outlook.com / Live / Hotmail), and lands in the authenticated shell, with the same
create-or-link behavior as Google. Which Microsoft account types are accepted —
personal, work/school, or both — is app configuration; the default accepts personal
accounts only, so work and school (organizational) accounts are refused out of the box.

**Why this priority**: Completes the default provider set; smaller audience than
Google or email, so it ships after both.

**Independent Test**: Complete a Microsoft personal-account sign-in round trip;
attempt a work/school account and confirm it is rejected.

**Acceptance Scenarios**:

1. **Given** a visitor with a personal Microsoft account, **When** they complete
   Microsoft sign-in, **Then** they are signed in with create-or-link behavior
   identical to Google.
2. **Given** the default configuration (personal only) and a user with a work/school
   Microsoft account, **When** they attempt to sign in with it, **Then** the attempt
   is refused and the login page explains that only personal Microsoft accounts are
   supported.
3. **Given** an app configured to accept both account types, **When** a work/school
   account completes Microsoft sign-in, **Then** they are signed in with the same
   create-or-link behavior.

---

### Edge Cases

- A provider returns an email that is not verified on the provider's side → sign-in is
  refused; no account is created or linked from unverified email claims.
- The same person signs in with Google one day and Microsoft the next, both bearing the
  same verified email → both link to the same single account.
- The magic-link email cannot be delivered (provider outage) → the visitor sees a
  neutral confirmation regardless (no enumeration), and the failure is recorded for the
  operator; the visitor can retry within the FR-013 rate limit.
- A visitor exceeds the magic-link request rate (per FR-013) → the visitor sees the
  same neutral 202 confirmation; no link is sent; rate-limit exceedance is recorded
  in server-side logs without exposing the email value.
- A callback arrives bearing a `next` query parameter → the value is ignored; the
  redirect target is read from the sealed `oauth_state` cookie only (per FR-014).
- A user who originally registered with a password uses an OAuth provider with the same
  email → they sign into the same account and their password continues to work.
- An app built on sane-core disables a method (e.g., turns Microsoft off) → that
  button/path disappears from the login page and direct attempts at the disabled path
  are refused.
- A sign-in attempt arrives with a tampered or replayed callback → it is rejected and
  no session is created.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST offer four sign-in methods on the login page by default:
  Google, Microsoft (personal accounts only), email magic link, and email+password.
- **FR-002**: System MUST allow each method (except at least one) to be disabled per
  app via configuration, removing it from the login page and refusing its flows.
- **FR-003**: System MUST accept only verified provider email claims, and MUST refuse
  sign-in when the provider cannot attest the email is verified.
- **FR-004**: System MUST create an account on first sign-in via any method, and MUST
  link subsequent sign-ins bearing the same verified email to that same account —
  never creating duplicates.
- **FR-005**: System MUST let each app configure which Microsoft account types it
  accepts — personal, work/school, or both — defaulting to personal only, and MUST
  refuse non-accepted account types with a clear explanation.
- **FR-006**: Magic links MUST be single-use, MUST expire after a short validity window
  (15 minutes), MUST be invalidated once used or expired, and requesting a new link
  MUST invalidate any prior unexpired links for that email (one live link at a time).
- **FR-007**: Magic-link delivery MUST go through a swappable email-sending provider;
  the default provider is Resend. Swapping providers MUST NOT change any user-facing
  behavior.
- **FR-008**: All sign-in methods MUST converge on the same session: one session model,
  one logout, identical authenticated experience regardless of entry method.
- **FR-009**: System MUST NOT reveal whether an email address has an account through
  any login surface (magic-link request, password error, or OAuth linking), using
  neutral messaging everywhere.
- **FR-010**: Existing email+password login, registration, and logout MUST continue to
  work unchanged for current users.
- **FR-011**: System MUST record sign-in events (method, time, outcome) for the
  operator's audit purposes without ever recording secrets, link tokens, or passwords.
- **FR-012**: Failed or abandoned provider sign-ins (cancelled consent, tampered or
  replayed callbacks, provider errors) MUST return the visitor to the login page with
  a friendly message and MUST NOT create a session or account.
- **FR-013**: System MUST rate-limit magic-link requests at ≤5 requests per email
  address per rolling hour AND ≤20 requests per source IP per rolling hour. On
  exceed, the response MUST be the identical neutral 202 ("If that address can sign
  in, a link is on its way.") used for successful requests, preserving the
  no-enumeration guarantee (FR-009). The system MUST NOT emit `Retry-After`
  headers, timing differences, or any other signal that distinguishes rate-limited
  from non-rate-limited responses. Rate-limit exceedance MUST be recorded
  server-side without exposing the email value to log readers.
- **FR-014**: System MUST read the post-login `next` redirect target only from the
  sealed `oauth_state` cookie placed by the authorize endpoint, MUST ignore any
  `next` value present on the callback query string, and MUST re-validate the
  cookie-sourced `next` as an app-relative path at use time (rejecting absolute
  URLs, scheme-relative URLs, and ambiguous separators). Rejection MUST route to
  `/login?notice=oauth_invalid` with no session created.

### Key Entities

- **User**: A person's account, keyed by verified email; may have a password, linked
  external identities, neither, or both.
- **External Identity**: A link between a User and an outside identity provider
  (Google or Microsoft), recording the provider and the provider's stable subject
  identifier; one User may hold several.
- **Magic Link Token**: A short-lived, single-use sign-in credential tied to an email
  address; consumed on use, expired by time.
- **Session**: The single logged-in state all methods converge on (already exists
  today).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A brand-new visitor can go from the login page to the authenticated
  shell via Google in under 60 seconds and at most 4 clicks (excluding provider-side
  credential entry).
- **SC-002**: Magic-link emails arrive within 60 seconds for 95% of requests; a link
  is usable exactly once, and 100% of reuse/expiry attempts are refused.
- **SC-003**: Across all four methods, sign-ins with the same verified email always
  land in one account — zero duplicate accounts in testing.
- **SC-004**: 100% of existing password-based users can still sign in unchanged after
  rollout (zero auth regressions in the existing test suite).
- **SC-005**: No login surface discloses account existence: enumeration probes against
  every method return indistinguishable responses.
- **SC-006**: An app operator can disable any single method through configuration and
  see it removed from the login page without code changes.

## Assumptions

- Self-service account creation is open via all methods, mirroring today's open
  `/register` behavior; instance-level signup restriction is a separate future concern.
- Account linking is automatic on matching verified email; no extra confirmation step
  is required for v1 (consistent with the decision that provider emails must be
  verified).
- Google and Microsoft cover the OAuth need for v1; no other social providers are in
  scope. Apple/GitHub etc. may arrive later via the same pattern.
- The existing session model, cookie behavior, and logout are reused as-is; this
  feature adds entry paths, not a new session system.
- Email+password remains enabled by default everywhere; "at least one method enabled"
  is enforced by configuration validation, not at runtime.
- Operator-facing audit visibility beyond structured logs (e.g., a sign-in history UI)
  is out of scope for this feature.
