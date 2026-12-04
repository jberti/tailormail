"""Template rendering (Liquid), validation and HTML sanitising (design 4.4)."""

import re
from dataclasses import dataclass, field

import html2text
import nh3
from liquid import Environment, FalsyStrictUndefined
from liquid.exceptions import LiquidError, UndefinedVariableError
from markupsafe import Markup

ALLOWED_ROOTS = {"recipient", "content", "agent", "unsubscribe_url"}
AGENT_VARIABLES = {"agent.subject", "agent.body"}
SLOT = "agent.body"
UNSUBSCRIBE = "unsubscribe_url"

# FalsyStrictUndefined: a missing value raises when printed, but ``| default:`` still works.
_env = Environment(undefined=FalsyStrictUndefined, autoescape=True)

_TAGS = {"p", "br", "ul", "ol", "li", "strong", "em", "h3", "a"}
_cleaner = nh3.Cleaner(
    tags=_TAGS,
    attributes={"a": {"href"}},
    url_schemes={"https", "mailto"},
    link_rel="noopener noreferrer",
    strip_comments=True,
)


class TemplateProblem(Exception):
    pass


def sanitize_html(value: str) -> str:
    """Keep only the formatting tags an email body needs. Scripts, styles, attributes and
    non-https links are dropped."""
    return _cleaner.clean(value)


def html_to_text(value: str) -> str:
    converter = html2text.HTML2Text()
    converter.ignore_images = True
    converter.body_width = 0
    converter.ignore_emphasis = False
    return converter.handle(value).strip()


def parse(frame: str):
    try:
        return _env.parse(frame)
    except LiquidError as exc:
        raise TemplateProblem(f"Template syntax error: {exc}") from exc


def referenced_variables(frame: str) -> set[str]:
    return set(parse(frame).global_variable_paths())


def check_frame(frame: str) -> None:
    """Static checks made when a template is saved."""
    paths = referenced_variables(frame)
    unknown = sorted(p for p in paths if p.split(".")[0] not in ALLOWED_ROOTS)
    if unknown:
        raise TemplateProblem(
            "Unknown variable(s): " + ", ".join(unknown) + ". Use recipient.*, content.*, agent.* "
            "or unsubscribe_url."
        )
    bad_agent = sorted(p for p in paths if p.startswith("agent.") and p not in AGENT_VARIABLES)
    if bad_agent:
        raise TemplateProblem("Unknown agent variable(s): " + ", ".join(bad_agent))
    if SLOT not in paths:
        raise TemplateProblem("The template must contain the {{ agent.body }} slot")
    if UNSUBSCRIBE not in paths:
        raise TemplateProblem("The template must contain {{ unsubscribe_url }} (unsubscribe link)")


def recipient_context(recipient) -> dict:
    ctx: dict = {}
    ctx.update({k: v for k, v in (recipient.fields or {}).items()})
    ctx.update({"name": recipient.name, "email": recipient.email, "type": recipient.type})
    return ctx


@dataclass
class Rendered:
    html: str
    text: str


def render_frame(
    frame: str,
    *,
    recipient: dict,
    content: dict,
    agent_subject: str,
    agent_body_html: str,
    unsubscribe_url: str,
) -> Rendered:
    template = parse(frame)
    context = {
        "recipient": recipient,
        "content": content,
        "agent": {"subject": agent_subject, "body": Markup(sanitize_html(agent_body_html))},
        "unsubscribe_url": unsubscribe_url,
    }
    try:
        html = template.render(context)
    except UndefinedVariableError as exc:
        raise TemplateProblem(f"Missing value for {_variable_name(exc)}") from exc
    except LiquidError as exc:
        raise TemplateProblem(f"Template error: {exc}") from exc
    return Rendered(html=html, text=html_to_text(html))


_NAME = re.compile(r"^(\S+) is undefined")


def _variable_name(exc: Exception) -> str:
    message = getattr(exc, "message", None) or str(exc)
    match = _NAME.match(message.strip())
    return match.group(1) if match else message.strip().splitlines()[0]


def _set_path(ctx: dict, path: str) -> None:
    node = ctx
    parts = path.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
        if not isinstance(node, dict):
            return
    node.setdefault(parts[-1], "x")


def missing_variables(frame: str, *, recipient: dict, content: dict) -> list[str]:
    """Variables that would be undefined (and have no ``default``) for this recipient and content."""
    template = parse(frame)
    context: dict = {
        "recipient": dict(recipient),
        "content": dict(content),
        "agent": {"subject": "x", "body": "x"},
        "unsubscribe_url": "x",
    }
    missing: list[str] = []
    for _ in range(50):
        try:
            template.render(context)
            return missing
        except UndefinedVariableError as exc:
            name = _variable_name(exc)
            if name in missing:
                return missing
            missing.append(name)
            _set_path(context, name)
        except LiquidError:
            return missing
    return missing


@dataclass
class MissingValue:
    variable: str
    source: str  # "recipient" or "weekly content"
    count: int = 0
    examples: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "variable": self.variable,
            "source": self.source,
            "count": self.count,
            "recipients": self.examples,
        }


def validate_for_recipients(frame: str, recipients: list, content: dict | None) -> list[dict]:
    """R3.3: report each missing placeholder, naming the recipients or the weekly content."""
    check_frame(frame)
    content = content or {}
    found: dict[str, MissingValue] = {}
    for recipient in recipients or [None]:
        ctx = recipient_context(recipient) if recipient is not None else {}
        for name in missing_variables(frame, recipient=ctx, content=content):
            root = name.split(".")[0]
            if root == "content":
                found.setdefault(name, MissingValue(name, "weekly content")).count = 1
            elif root == "recipient" and recipient is not None:
                item = found.setdefault(name, MissingValue(name, "recipient"))
                item.count += 1
                if len(item.examples) < 5:
                    item.examples.append(recipient.email)
    return [m.as_dict() for m in found.values()]
