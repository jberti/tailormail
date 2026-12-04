from email import policy
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid


def build_mime(
    *,
    subject: str,
    html: str,
    text: str,
    from_name: str,
    from_address: str,
    to_address: str,
    unsubscribe_url: str,
    mailto_unsubscribe: str | None = None,
) -> EmailMessage:
    """multipart/alternative message with one-click unsubscribe headers (RFC 8058)."""
    # 998 is the RFC 5322 line limit. With the default 78 a long URL cannot be folded and Python would
    # RFC 2047-encode it, which breaks the List-Unsubscribe header.
    msg = EmailMessage(policy=policy.SMTP.clone(max_line_length=998))
    msg["Subject"] = subject
    msg["From"] = formataddr((from_name, from_address)) if from_name else from_address
    msg["To"] = to_address
    msg["Date"] = formatdate(localtime=False)
    domain = from_address.split("@", 1)[1] if "@" in from_address else "localhost"
    msg["Message-ID"] = make_msgid(domain=domain)
    targets = [f"<{unsubscribe_url}>"]
    if mailto_unsubscribe:
        targets.append(f"<mailto:{mailto_unsubscribe}>")
    msg["List-Unsubscribe"] = ", ".join(targets)
    msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg
