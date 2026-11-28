"""Validate consent in the actual form and published policy of a static bundle."""
from html.parser import HTMLParser
from pathlib import Path
import re


class ConsentMarkup(HTMLParser):
    def __init__(self, html, target):
        super().__init__(convert_charrefs=True)
        self.revisions = []
        self.links = set()
        self.target = target
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "a":
            self.links.add(fields.get("href"))
        if fields.get("id") == self.target:
            if self.target == "upload-consent" and (tag != "input" or fields.get("type") != "checkbox"
                    or fields.get("name") != "consent" or "required" not in fields):
                raise ValueError("Consent checkbox must require an explicit choice.")
            self.revisions.append(fields.get("data-consent-version") or "")


def check_consent(root: Path):
    form = ConsentMarkup((root / "index.html").read_text(encoding="utf-8"), "upload-consent")
    policy_html = (root / "privacy.html").read_text(encoding="utf-8")
    policy = ConsentMarkup(policy_html, "consent")
    if any(mark in policy_html for mark in ("[заполнить", "[указать", "[ФИО", "PLACEHOLDER", "TODO_PRIVACY")):
        raise ValueError("Privacy page still contains placeholders.")
    if (len(form.revisions) != 1 or policy.revisions != form.revisions
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-v[1-9][0-9]*)?", form.revisions[0])):
        raise ValueError("Form must match the published consent revision.")
    if not {"privacy.html", "privacy.html#consent"} <= form.links:
        raise ValueError("Client consent must link to the published privacy page.")
