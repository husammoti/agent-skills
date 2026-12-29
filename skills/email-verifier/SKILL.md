---
name: email-verifier
description: Real-time email validation and mailbox existence verification. Checks RFC 5322 syntax, disposable domains, DNS MX records, catch-all status, and optional SMTP handshake (EHLO/MAIL FROM/RCPT TO) without sending an email. Use when validating contact or lead lists, or checking whether an email address can receive mail.
license: MIT
---

# Email Verifier Skill

A zero-third-party-API email verification tool that checks whether an email address is syntactically valid, non-disposable, routed to active mail servers, and (optionally) accepted by the remote SMTP server without sending a message.

## Requirements

- Python 3.8+
- [`dnspython`](https://www.dnspython.org/): `pip install dnspython`
- Outbound TCP port `25` access (required only for SMTP mailbox probes; use `--no-smtp` if your network or cloud host blocks port 25)

## How It Works

The script at [`scripts/verify_email.py`](scripts/verify_email.py) runs a 5-stage validation pipeline:

1. **Syntax Validation (RFC 5322):** Checks overall length (≤ 254), local-part length (≤ 64), character rules, and domain structure.
2. **Disposable Domain Detection:** Flags common temporary/burner domains (`mailinator.com`, `10minutemail.com`, `tempmail.com`, `yopmail.com`, `guerrillamail.com`, and others in `DISPOSABLE_DOMAINS`).
3. **DNS MX Record Discovery:** Resolves domain `MX` records sorted by priority, falling back to `A` records if no `MX` record exists.
4. **Optional SMTP Handshake (`EHLO` / `MAIL FROM` / `RCPT TO`):**
   - Connects to the primary MX host on port 25.
   - Issues `EHLO` (falling back to `HELO`) and `MAIL FROM`.
   - Probes `RCPT TO:<target_email>` and classifies the response:
     - `250`: Mailbox exists and accepts mail (`EXISTS` or `CATCH_ALL_DELIVERABLE`).
     - `550 / 551 / 552 / 553 / 554`: Mailbox does not exist (`DOES_NOT_EXIST`), unless the response text indicates an anti-spam or policy block (`POLICY_PROTECTED`).
     - `421 / 450 / 451 / 452`: Temporary greylisting or rate-limiting (`GREYLISTED_OR_TEMP_REJECT`).
5. **Catch-All Detection:** Probes a randomized non-existent address (`chk_<random>@domain`) first to detect domains that accept all recipients.

> **Note:** When running live SMTP probes against external mail servers, pass `--helo-domain` and `--mail-from` using a domain you control (or set `EMAIL_VERIFIER_HELO_DOMAIN` and `EMAIL_VERIFIER_MAIL_FROM`). Many servers reject or rate-limit probes from placeholder domains such as `verifier.local` or `example.com`.

## CLI Usage

Run from the skill directory (or pass the relative path to `scripts/verify_email.py`):

### Single or Multiple Addresses
```bash
python3 scripts/verify_email.py alice@example.com bob@example.org
```

### Custom SMTP Identity (Recommended for Live Probes)
```bash
python3 scripts/verify_email.py \
  --helo-domain mail.example.org \
  --mail-from verify@example.org \
  --timeout 8 \
  alice@example.com
```

### Batch File Verification
One email address per line; blank lines and `#` comments are ignored:
```bash
python3 scripts/verify_email.py -f emails.txt
```

### JSON Output (For Pipelines & Automation)
```bash
python3 scripts/verify_email.py --json alice@example.com
```

### Syntax, Disposable & DNS MX Only (Skip SMTP Port 25)
```bash
python3 scripts/verify_email.py --no-smtp alice@example.com
```

## Configuration

| CLI Flag | Environment Variable | Default | Description |
| :--- | :--- | :--- | :--- |
| `--helo-domain` | `EMAIL_VERIFIER_HELO_DOMAIN` | `verifier.local` | Hostname sent in `EHLO`/`HELO` |
| `--mail-from` | `EMAIL_VERIFIER_MAIL_FROM` | `verify@example.com` | Envelope sender used in `MAIL FROM` |
| `--timeout` | — | `6.0` | Socket timeout in seconds for DNS/SMTP |
| `--no-smtp` | — | `false` | Skip SMTP handshake; check syntax, disposable list, and DNS MX only |
| `--json` | — | `false` | Print structured JSON array to stdout |
| `-f`, `--file` | — | — | Read candidate email addresses from a text file |

## Python Integration

```python
import sys
sys.path.insert(0, "scripts")

from verify_email import verify_email

result = verify_email(
    "alice@example.com",
    check_mailbox=True,
    helo_host="mail.example.org",
    mail_from="verify@example.org",
)

if result["exists"] is True:
    print("Mailbox confirmed and deliverable.")
elif result["catch_all"]:
    print("Domain uses catch-all; mail may be accepted but mailbox is unconfirmed.")
elif result["exists"] is False:
    print(f"Invalid or undeliverable: {result['diagnosis']}")
else:
    print(f"Unconfirmed: {result['diagnosis']}")
```

Key fields in each returned dictionary:
- `exists`: `True` (confirmed `250` on non-catch-all), `False` (invalid syntax, disposable, no MX, or hard `5xx` user-unknown), or `None` (skipped, catch-all, policy-protected, greylisted, or connection failed).
- `deliverable`: `True` if mail could plausibly be delivered, `False` otherwise.
- `catch_all`: `True` if the randomized probe also returned `250`.
- `diagnosis`: Human-readable summary of the result.

## Exit Codes

- `0`: All tested addresses passed validation (`deliverable` is `True` and `exists` is not `False`).
- `1`: One or more addresses failed syntax, were disposable, lacked MX/A records, or were rejected as non-existent — or invalid CLI arguments / missing file / missing `dnspython`.
