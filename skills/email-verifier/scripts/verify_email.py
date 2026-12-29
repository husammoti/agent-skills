#!/usr/bin/env python3
"""
email-verifier: Fast, zero-API email validation and optional SMTP mailbox checker.

Validates:
1. Syntax (RFC 5322)
2. Disposable / temporary email domains
3. DNS MX records and priority (with A-record fallback)
4. Optional SMTP handshake (EHLO/HELO, MAIL FROM, RCPT TO)
5. Catch-all domain detection
"""

import argparse
import json
import os
import random
import re
import smtplib
import socket
import string
import sys
from typing import Any, Dict, List

try:
    import dns.resolver
except ImportError:
    dns = None

# Common disposable/burner domains
DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com",
    "trashmail.com", "yopmail.com", "getairmail.com", "dispostable.com",
    "sharklasers.com", "guerrillamailblock.com", "pokemail.net", "spam4.me",
    "burnermail.io", "inboxkitten.com", "fakeinbox.com", "mytemp.email",
}

# Free consumer webmail domains
FREE_DOMAINS = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com",
    "aol.com", "zoho.com", "protonmail.com", "mail.com", "gmx.com", "yandex.com",
}

DEFAULT_HELO_DOMAIN = os.environ.get("EMAIL_VERIFIER_HELO_DOMAIN", "verifier.local")
DEFAULT_MAIL_FROM = os.environ.get("EMAIL_VERIFIER_MAIL_FROM", "verify@example.com")

SYNTAX_REGEX = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+\Z"
)


def check_syntax(email: str) -> bool:
    if not email or len(email) > 254:
        return False
    parts = email.split("@")
    if len(parts) != 2:
        return False
    user, domain = parts
    if len(user) > 64 or not user or not domain:
        return False
    return bool(SYNTAX_REGEX.match(email))


def get_mx_records(domain: str, timeout: float = 5.0) -> List[str]:
    if dns is None:
        raise RuntimeError(
            "dnspython is required for DNS MX lookup. Install it with: pip install dnspython"
        )
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=timeout)
        sorted_records = sorted(answers, key=lambda r: r.preference)
        return [str(r.exchange).rstrip(".") for r in sorted_records]
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.resolver.LifetimeTimeout, Exception):
        # Fallback to A record if no MX record exists
        try:
            answers = dns.resolver.resolve(domain, "A", lifetime=timeout)
            if answers:
                return [domain]
        except Exception:
            pass
    return []


def verify_smtp(
    email: str,
    mx_host: str,
    helo_host: str = DEFAULT_HELO_DOMAIN,
    mail_from: str = DEFAULT_MAIL_FROM,
    timeout: float = 6.0,
) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "status": "UNKNOWN",
        "code": None,
        "message": "",
        "catch_all": False,
    }

    if any(ch.isspace() for ch in helo_host) or any(ch.isspace() for ch in mail_from):
        result["message"] = "helo_host and mail_from must not contain whitespace or control characters"
        return result

    server = None
    try:
        server = smtplib.SMTP(timeout=timeout)
        server.connect(mx_host, 25)
        ehlo_code, _ = server.ehlo(helo_host)
        if not (200 <= ehlo_code <= 299):
            server.helo(helo_host)

        # Test catch-all first with a random address on the same domain
        domain = email.split("@")[1]
        rnd_user = "chk_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=14))
        rnd_email = f"{rnd_user}@{domain}"

        mail_code, mail_resp = server.mail(mail_from)
        if not (200 <= mail_code <= 299):
            result["code"] = mail_code
            result["message"] = mail_resp.decode("utf-8", errors="ignore").strip()
            result["status"] = "MAIL_FROM_REJECTED"
            return result
        rnd_code, _ = server.rcpt(rnd_email)
        is_catch_all = rnd_code == 250
        result["catch_all"] = is_catch_all

        server.rset()

        # Now probe the real recipient email
        mail_code, mail_resp = server.mail(mail_from)
        if not (200 <= mail_code <= 299):
            result["code"] = mail_code
            result["message"] = mail_resp.decode("utf-8", errors="ignore").strip()
            result["status"] = "MAIL_FROM_REJECTED"
            return result
        code, resp = server.rcpt(email)
        resp_msg = resp.decode("utf-8", errors="ignore").strip()

        result["code"] = code
        result["message"] = resp_msg

        if code == 250:
            result["status"] = "EXISTS" if not is_catch_all else "CATCH_ALL_DELIVERABLE"
        elif code in (550, 551, 552, 553, 554):
            # Distinguish true "no such user" from anti-spam / policy rejection
            msg_lower = resp_msg.lower()
            if any(
                term in msg_lower
                for term in ["policy", "service unavailable", "client host", "spam", "blocked", "relay", "rejected by"]
            ):
                result["status"] = "POLICY_PROTECTED"
            else:
                result["status"] = "DOES_NOT_EXIST"
        elif code in (421, 450, 451, 452):
            result["status"] = "GREYLISTED_OR_TEMP_REJECT"
        else:
            result["status"] = f"SMTP_{code}"

    except (
        socket.timeout,
        smtplib.SMTPConnectError,
        smtplib.SMTPServerDisconnected,
        ConnectionRefusedError,
        OSError,
    ) as exc:
        result["status"] = "CONNECTION_FAILED"
        result["message"] = str(exc)
    finally:
        if server:
            try:
                server.quit()
            except Exception:
                pass

    return result


def verify_email(
    email: str,
    check_mailbox: bool = True,
    helo_host: str = DEFAULT_HELO_DOMAIN,
    mail_from: str = DEFAULT_MAIL_FROM,
    timeout: float = 6.0,
) -> Dict[str, Any]:
    email = email.strip()
    result: Dict[str, Any] = {
        "email": email,
        "exists": False,
        "deliverable": False,
        "syntax_valid": False,
        "domain": "",
        "is_disposable": False,
        "is_free": False,
        "mx_records": [],
        "primary_mx": None,
        "smtp_status": None,
        "smtp_code": None,
        "smtp_message": "",
        "catch_all": False,
        "diagnosis": "",
    }

    # 1. Syntax check
    if not check_syntax(email):
        result["diagnosis"] = "Invalid email syntax (RFC 5322 failure)"
        return result

    result["syntax_valid"] = True
    domain = email.split("@")[1].lower()
    result["domain"] = domain

    # 2. Disposable check
    if domain in DISPOSABLE_DOMAINS:
        result["is_disposable"] = True
        result["diagnosis"] = "Disposable/temporary email service detected"
        return result

    result["is_free"] = domain in FREE_DOMAINS

    # 3. DNS MX check
    mx_records = get_mx_records(domain, timeout=timeout)
    result["mx_records"] = mx_records
    if not mx_records:
        result["diagnosis"] = f"Domain '{domain}' has no valid MX or A DNS records"
        return result

    result["primary_mx"] = mx_records[0]

    if not check_mailbox:
        result["exists"] = None
        result["deliverable"] = True
        result["diagnosis"] = "Syntax and MX records verified (SMTP mailbox check skipped)"
        return result

    # 4. SMTP mailbox existence check
    smtp_res = verify_smtp(
        email,
        mx_records[0],
        helo_host=helo_host,
        mail_from=mail_from,
        timeout=timeout,
    )
    result["smtp_status"] = smtp_res["status"]
    result["smtp_code"] = smtp_res["code"]
    result["smtp_message"] = smtp_res["message"]
    result["catch_all"] = smtp_res["catch_all"]

    if smtp_res["status"] == "EXISTS":
        result["exists"] = True
        result["deliverable"] = True
        result["diagnosis"] = "Confirmed: Mailbox exists and accepts messages (250 OK)"
    elif smtp_res["status"] == "CATCH_ALL_DELIVERABLE":
        result["exists"] = None
        result["deliverable"] = True
        result["diagnosis"] = "Deliverable (catch-all): Domain accepts all recipients; specific mailbox unconfirmed"
    elif smtp_res["status"] == "DOES_NOT_EXIST":
        result["exists"] = False
        result["deliverable"] = False
        result["diagnosis"] = f"Mailbox DOES NOT EXIST: Rejected by remote server ({smtp_res['code']} {smtp_res['message'][:80]})"
    elif smtp_res["status"] == "POLICY_PROTECTED":
        result["exists"] = None
        result["deliverable"] = True
        result["diagnosis"] = f"Protected / anti-spam policy active: Domain & MX active, probe blocked by gateway policy ({smtp_res['code']})"
    elif smtp_res["status"] == "GREYLISTED_OR_TEMP_REJECT":
        result["exists"] = None
        result["deliverable"] = True
        result["diagnosis"] = f"Greylisted / rate-limited: Server requires retry ({smtp_res['code']})"
    else:
        # If connection failed/blocked, domain has MX so it could still be deliverable
        result["exists"] = None
        result["deliverable"] = True
        result["diagnosis"] = f"MX active, but SMTP handshake could not complete ({smtp_res['status']})"

    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify whether an email address is valid, non-disposable, and can receive mail."
    )
    parser.add_argument("emails", nargs="*", help="One or more email addresses to verify")
    parser.add_argument("-f", "--file", help="File containing email addresses (one per line)")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument(
        "--no-smtp",
        action="store_true",
        help="Only check syntax, disposable domains, and DNS MX records without SMTP handshake",
    )
    parser.add_argument(
        "--helo-domain",
        default=DEFAULT_HELO_DOMAIN,
        help="Hostname sent in EHLO/HELO (env: EMAIL_VERIFIER_HELO_DOMAIN; default: verifier.local)",
    )
    parser.add_argument(
        "--mail-from",
        default=DEFAULT_MAIL_FROM,
        help="Envelope sender used in MAIL FROM (env: EMAIL_VERIFIER_MAIL_FROM; default: verify@example.com)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=6.0,
        help="Network timeout in seconds for DNS and SMTP operations (default: 6.0)",
    )
    args = parser.parse_args()

    target_emails: List[str] = []
    if args.emails:
        target_emails.extend(args.emails)
    if args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                for line in f:
                    entry = line.strip()
                    if entry and not entry.startswith("#"):
                        target_emails.append(entry)
        except Exception as exc:
            sys.stderr.write(f"Error reading file {args.file}: {exc}\n")
            sys.exit(1)

    if not target_emails:
        parser.print_help()
        sys.exit(1)

    results = []
    all_valid = True

    for email in target_emails:
        try:
            res = verify_email(
                email,
                check_mailbox=not args.no_smtp,
                helo_host=args.helo_domain,
                mail_from=args.mail_from,
                timeout=args.timeout,
            )
        except RuntimeError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            sys.exit(1)

        results.append(res)
        if not res["deliverable"] or res["exists"] is False:
            all_valid = False

        if not args.json:
            if res["smtp_status"] == "EXISTS":
                badge = "✅ [EXISTS / DELIVERABLE]"
            elif res["catch_all"] or res["smtp_status"] == "CATCH_ALL_DELIVERABLE":
                badge = "⚠️ [CATCH-ALL]"
            elif res["smtp_status"] == "POLICY_PROTECTED":
                badge = "🛡️ [GATEWAY PROTECTED]"
            elif res["exists"] is False:
                badge = "❌ [DOES NOT EXIST]"
            elif res["deliverable"] and res["smtp_status"] is None:
                badge = "✓ [MX VALID / SMTP SKIPPED]"
            else:
                badge = "❓ [UNCONFIRMED]"

            print(f"\n{badge} {res['email']}")
            print(f"  • Domain:      {res['domain']} ({'Free Webmail' if res['is_free'] else 'Corporate/Custom'})")
            print(f"  • MX Server:   {res['primary_mx'] or 'None'}")
            print(f"  • SMTP Code:   {res['smtp_code'] or 'N/A'}")
            print(f"  • Catch-All:   {'Yes' if res['catch_all'] else 'No'}")
            print(f"  • Diagnosis:   {res['diagnosis']}")

    if args.json:
        print(json.dumps(results, indent=2))

    sys.exit(0 if all_valid else 1)


if __name__ == "__main__":
    main()
