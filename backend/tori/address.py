"""The one spelling of an email address, shared by checks, lookups and keys."""

import idna

# The full stops IDNA reads as "." between labels: U+3002, U+FF0E, U+FF61.
ideographic_stops = "\u3002\uff0e\uff61"


def normalize_email(email: str) -> str:
    """One spelling of an address: trimmed, lower case, "." between domain labels."""
    local, separator, domain = email.strip().lower().partition("@")
    stops = str.maketrans(ideographic_stops, "...")
    return local + separator + domain.translate(stops)


def ascii_domain(domain: str) -> str:
    """The one DNS form of a domain (UTS46, non-transitional), for checks and keys.

    Raises UnicodeError. Labels are not held to IDNA2008: emoji domains stay usable.
    """
    mapped = idna.uts46_remap(domain, std3_rules=False, transitional=False)
    labels = [
        label if label.isascii() else "xn--" + label.encode("punycode").decode()
        for label in mapped.split(".")
    ]
    # A last empty label is a trailing dot: Mailbox refuses it, older orders have it.
    if any(len(label) > 63 for label in labels) or "" in labels[:-1]:
        raise UnicodeError("Invalid domain label")
    return ".".join(labels)
