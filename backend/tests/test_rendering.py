import email
import uuid

import pytest

from app.models.recipients import Recipient
from app.services import rendering
from app.services.emailbuilder import build_mime

API = "/api/v1"
FRAME = (
    "<html><body><h1>{{ content.headline }}</h1><p>Hi {{ recipient.name | default: 'there' }},</p>"
    "{{ agent.body }}<p>Lane: {{ recipient.trade_lane }}</p>"
    '<p><a href="{{ unsubscribe_url }}">Unsubscribe</a></p></body></html>'
)


def recipient(**kw):
    return Recipient(
        id=uuid.uuid4(),
        email=kw.pop("email", "a@example.com"),
        name=kw.pop("name", "Ana"),
        type="client",
        fields=kw,
    )


def test_referenced_variables_and_static_checks():
    paths = rendering.referenced_variables(FRAME)
    assert {
        "content.headline",
        "recipient.name",
        "recipient.trade_lane",
        "agent.body",
        "unsubscribe_url",
    } <= paths
    rendering.check_frame(FRAME)
    with pytest.raises(rendering.TemplateProblem, match="agent.body"):
        rendering.check_frame("<p>{{ unsubscribe_url }}</p>")
    with pytest.raises(rendering.TemplateProblem, match="unsubscribe_url"):
        rendering.check_frame("<p>{{ agent.body }}</p>")
    with pytest.raises(rendering.TemplateProblem, match="Unknown variable"):
        rendering.check_frame("{{ agent.body }}{{ unsubscribe_url }}{{ secrets.key }}")
    with pytest.raises(rendering.TemplateProblem, match="syntax"):
        rendering.check_frame("{% if %}{{ agent.body }}{{ unsubscribe_url }}")


def test_render_fills_values_and_escapes_recipient_data():
    r = recipient(name="<script>alert(1)</script>", trade_lane="Santos-Rotterdam")
    out = rendering.render_frame(
        FRAME,
        recipient=rendering.recipient_context(r),
        content={"headline": "Rates & news"},
        agent_subject="s",
        agent_body_html="<p>Hello <b>bold</b></p>",
        unsubscribe_url="https://x/u/t",
    )
    assert "<script>" not in out.html and "&lt;script&gt;" in out.html
    assert "Rates &amp; news" in out.html and "Santos-Rotterdam" in out.html
    assert "https://x/u/t" in out.html
    assert "<b>" not in out.html  # not on the allowlist
    assert "Santos-Rotterdam" in out.text  # plain text is decoded text, not markup


def test_default_filter_and_missing_value_error():
    r = recipient(name="")
    out = rendering.render_frame(
        "{{ recipient.name | default: 'there' }}{{ agent.body }}{{ unsubscribe_url }}",
        recipient=rendering.recipient_context(r),
        content={},
        agent_subject="s",
        agent_body_html="<p>x</p>",
        unsubscribe_url="u",
    )
    assert out.html.startswith("there")
    with pytest.raises(rendering.TemplateProblem, match="recipient.trade_lane"):
        rendering.render_frame(
            FRAME,
            recipient=rendering.recipient_context(r),
            content={"headline": "h"},
            agent_subject="s",
            agent_body_html="<p>x</p>",
            unsubscribe_url="u",
        )


def test_validate_names_variable_and_where_it_is_missing():
    with_lane = recipient(email="has@example.com", trade_lane="A-B")
    without = recipient(email="no@example.com")
    result = rendering.validate_for_recipients(FRAME, [with_lane, without], {})
    by_var = {m["variable"]: m for m in result}
    assert by_var["content.headline"]["source"] == "weekly content"
    lane = by_var["recipient.trade_lane"]
    assert lane["source"] == "recipient" and lane["count"] == 1 and lane["recipients"] == ["no@example.com"]
    assert "recipient.name" not in by_var  # has a default
    ok = rendering.validate_for_recipients(FRAME, [with_lane], {"headline": "h"})
    assert ok == []


@pytest.mark.parametrize(
    "dirty,absent",
    [
        ("<p>ok</p><script>alert(1)</script>", "script"),
        ('<p onclick="x()">hi</p>', "onclick"),
        ('<a href="javascript:alert(1)">x</a>', "javascript"),
        ('<a href="http://insecure.example">x</a>', "http://"),
        ('<img src="https://x/y.png" onerror="z()">', "<img"),
        ('<p style="color:red">x</p><style>p{}</style>', "style"),
        ("<!-- hidden -->text", "hidden"),
    ],
)
def test_sanitizer_removes_dangerous_content(dirty, absent):
    assert absent not in rendering.sanitize_html(dirty)


def test_sanitizer_keeps_allowed_formatting():
    clean = rendering.sanitize_html(
        "<h3>T</h3><p>a <strong>b</strong> <em>c</em></p><ul><li>d</li></ul>"
        '<a href="https://ok.example/p">l</a><a href="mailto:a@b.com">m</a>'
    )
    for fragment in (
        "<h3>",
        "<strong>",
        "<em>",
        "<li>",
        'href="https://ok.example/p"',
        'href="mailto:a@b.com"',
    ):
        assert fragment in clean


def test_mime_has_unsubscribe_headers_and_both_parts():
    msg = build_mime(
        subject="Hi",
        html="<p>x</p>",
        text="x",
        from_name="Acme",
        from_address="news@acme.com",
        to_address="a@example.com",
        unsubscribe_url="https://x/u/t",
    )
    parsed = email.message_from_bytes(msg.as_bytes())
    assert parsed["List-Unsubscribe"] == "<https://x/u/t>"
    assert parsed["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert parsed["Message-ID"] and parsed["Date"]
    assert [p.get_content_type() for p in parsed.walk()] == [
        "multipart/alternative",
        "text/plain",
        "text/html",
    ]


def test_template_api(make, client, db):
    op = make.operator_headers()
    bad = client.post(
        f"{API}/templates", headers=op, json={"name": "t", "html_frame": "<p>{{ unsubscribe_url }}</p>"}
    )
    assert bad.status_code == 422 and "agent.body" in bad.json()["error"]["message"]
    ok = client.post(f"{API}/templates", headers=op, json={"name": "t", "html_frame": FRAME})
    assert ok.status_code == 201 and ok.json()["version"] == 1
    tid = ok.json()["id"]
    upd = client.patch(
        f"{API}/templates/{tid}", headers=op, json={"name": "t2", "html_frame": FRAME + "<!-- v2 -->"}
    )
    assert upd.json()["version"] == 2
    same = client.patch(
        f"{API}/templates/{tid}", headers=op, json={"name": "t3", "html_frame": FRAME + "<!-- v2 -->"}
    )
    assert same.json()["version"] == 2
    assert client.delete(f"{API}/templates/{tid}", headers=op).status_code == 403
    admin = make.admin_headers()
    assert client.delete(f"{API}/templates/{tid}", headers=admin).status_code == 204


def test_validate_endpoint_against_segment(make, client, db):
    op = make.operator_headers()
    db.add_all(
        [
            Recipient(email="a@example.com", name="A", type="client", fields={"trade_lane": "X-Y"}),
            Recipient(email="b@example.com", name="B", type="client", fields={}),
        ]
    )
    db.commit()
    seg = client.post(f"{API}/segments", headers=op, json={"name": "all"}).json()
    r = client.post(
        f"{API}/templates/validate",
        headers=op,
        json={"html_frame": FRAME, "segment_id": seg["id"], "content": {}},
    ).json()
    assert r["valid"] is False
    assert any("recipient.trade_lane" in e and "b@example.com" in e for e in r["errors"])
    assert any("content.headline" in e and "weekly content" in e for e in r["errors"])
    good = client.post(
        f"{API}/templates/validate",
        headers=op,
        json={
            "html_frame": FRAME.replace("{{ recipient.trade_lane }}", "-"),
            "segment_id": seg["id"],
            "content": {"headline": "h"},
        },
    ).json()
    assert good == {"valid": True, "errors": [], "missing": []}
    broken = client.post(f"{API}/templates/validate", headers=op, json={"html_frame": "<p>x</p>"}).json()
    assert broken["valid"] is False and "agent.body" in broken["errors"][0]


def test_long_unsubscribe_url_stays_a_plain_header():
    url = "https://mail.example.com/u/" + "A" * 120
    msg = build_mime(
        subject="Hi",
        html="<p>x</p>",
        text="x",
        from_name="",
        from_address="n@acme.com",
        to_address="a@example.com",
        unsubscribe_url=url,
    )
    assert f"List-Unsubscribe: <{url}>" in msg.as_string()
