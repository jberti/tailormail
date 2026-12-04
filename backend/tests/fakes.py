import threading

from app.services.agent.base import GeneratedEmail, ProviderError


class FakeProvider:
    """Scripted provider. ``script`` items: GeneratedEmail, ProviderError (raised) or a callable(payload)."""

    def __init__(self, script=None, default=None):
        self.script = list(script or [])
        self.default = default
        self.calls: list[dict] = []
        self.verified = 0
        self.verify_error: ProviderError | None = None
        self._lock = threading.Lock()

    def generate(self, *, system, payload, max_tokens):
        with self._lock:
            self.calls.append({"system": system, "payload": payload, "max_tokens": max_tokens})
            item = self.script.pop(0) if self.script else self.default
        if callable(item):
            item = item(payload)
        if item is None:
            name = payload["recipient"]["name"] or "there"
            item = GeneratedEmail(
                subject=f"Opportunity for {name}", body_html=f"<p>Hello {name}, new FCL option.</p>"
            )
        if isinstance(item, Exception):
            raise item
        return item

    def verify(self):
        self.verified += 1
        if self.verify_error:
            raise self.verify_error
