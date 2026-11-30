"""Validation helpers for Pakistani CNIC numbers, mobile numbers and e-mail."""

import re

_CNIC_RE = re.compile(r"(\d{5})-?(\d{7})-?(\d)", re.ASCII)
_PHONE_RE = re.compile(r"03\d{9}", re.ASCII)
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalize_cnic(value):
    """Return the CNIC as 13 digits (no dashes), or None if it is not valid.

    Accepted: 12345-1234567-1 or 1234512345671.

    What can be checked without access to NADRA's database:
      * exactly 13 digits (5 + 7 + 1)
      * first digit is a real region code (1-8)
      * not an obviously fake number such as 1111111111111
    """
    value = (value or "").strip().replace(" ", "")
    match = _CNIC_RE.fullmatch(value)
    if not match:
        return None
    digits = "".join(match.groups())
    if digits[0] not in "12345678":
        return None
    if len(set(digits)) == 1:
        return None
    return digits


def normalize_phone(value):
    """Return a Pakistani mobile number as 03XXXXXXXXX, or None if invalid.

    Accepted: 0300-1234567, 03001234567, +92 300 1234567, 0092 300 1234567,
    923001234567 and 3001234567.
    """
    s = re.sub(r"[\s\-()]", "", value or "")
    for prefix in ("+92", "0092"):
        if s.startswith(prefix):
            rest = s[len(prefix):]
            s = rest if rest.startswith("0") else "0" + rest
            break
    else:
        if s.startswith("92") and len(s) == 12:
            s = "0" + s[2:]
        elif s.startswith("3") and len(s) == 10:
            s = "0" + s
    return s if _PHONE_RE.fullmatch(s) else None


def mask_cnic(digits):
    """3520212345671 -> *****-***567-1 (shown on the profile page)."""
    return "*****-***" + digits[9:12] + "-" + digits[12]


def mask_phone(phone):
    """03001234567 -> 0300*****67"""
    return phone[:4] + "*" * 5 + phone[-2:]
