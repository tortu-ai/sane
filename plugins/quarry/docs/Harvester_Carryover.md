# Harvester carry-over

`plugins/harvester` (a pre-Sane Gmail/IMAP receipt harvester) was removed
in favour of building its pieces into the Datamine plugins. It was the early
version of Quarry's email adapter, but only about a fifth of it was
acquisition; the rest was a receipts pipeline that belongs to Foundry,
Factory and Ledger. Quarry's constitution keeps Quarry out of classifying,
transforming and deduping content.

The last tree that holds harvester is commit `e7ee47f` in the private repo.
Read it there for reference; don't copy it wholesale. Pick features up one at
a time as they're needed.

## Parity checklist

Sign off that this list is complete before the removal merges. Nothing on it
exists in another plugin yet: Quarry, Foundry, Factory, Ledger, oauth-connect
and api-key-connect are README-only. Build each feature when it's needed and
tick it here when it lands.

### Quarry (email adapter)

- [ ] IMAP over SSL with app passwords, read-only mailbox select with INBOX fallback
- [ ] Gmail search (X-GM-RAW, batched) with a plain IMAP SEARCH fallback
- [ ] Gmail API metadata scan with rate-limit backoff (token handling in oauth-connect)
- [ ] Message-id dedupe across queries (provenance, not content dedupe); headers first, full message only when needed
- [ ] MIME decoding; PDF attachments stored as raw items with provenance (sane-core's media store exists)
- [ ] Several accounts: one Connection per account (sane-core's connection store exists)
- [ ] A date-range window per source (harvester only knew calendar tax years)
- [ ] Dry-run preview of what a source would fetch; source-level ignore list
- [ ] Saved query presets (harvester's keyword profiles) and body ("deep") search; both were broken in harvester
- [ ] Incremental polling with a per-source cursor, and schedules (harvester never had these; sane-core has no scheduler yet)

### Foundry

- [ ] Vendor matching and name guessing (its vendor list shows personal spending; keep it out of any public repo)
- [ ] Amount extraction and the "is this an invoice" check
- [ ] Subject-pattern mining, sender-domain grouping, bulk classify by domain
- [ ] The classify/review queue (the business/personal flag feeds Ledger)

### Factory and Ledger

- [ ] HTML-to-PDF, file naming, filing by vendor and tax year
- [ ] The CSV index; XLSX import and export
- [ ] Excel and Google Sheets reports (both broken in harvester)

### Connections and console

- [ ] Credential setup in oauth-connect and api-key-connect, replacing harvester's plaintext files in the home folder
- [ ] Viewer and stats screens rebuilt as React console pages, not ported from SvelteKit

### Undecided

- [ ] Gmail filter and label creation: it writes to the mailbox, so it needs its own opt-in capability, or it's dropped

### Already covered

- [x] harvester's `tortu` CLI: the `sane` CLI
- [x] its hand-rolled migrations: Alembic
- [x] its Flask UI: superseded by the console

Ideas harvester only planned (OCR, reconciling, statements, AI classification,
a tax package, search) belong in the Foundry, Ledger and Lumen backlogs.

## Watch-outs if you lift its IMAP code

- Multi-word vendor names weren't quoted in Gmail searches.
- The Gmail API date range dropped December 31.
- Dry run still created output folders.
- It needed Python 3.13, above sane-core's `<3.13`.
