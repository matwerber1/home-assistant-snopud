"""Read MyMeter form controls without executing portal scripts."""

import json
import re
from html.parser import HTMLParser

TOKEN = "__RequestVerificationToken"


class Inputs(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.values = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if (
            tag == "input"
            and (key := data.get("name"))
            and data.get("type") != "checkbox"
        ):
            self.values.setdefault(key, data.get("value", ""))


def login(html, email, password):
    fields = Inputs(html).values
    return {
        TOKEN: fields[TOKEN],
        "LoginEmail": email,
        "LoginPassword": password,
        **{
            k: fields[k]
            for k in (
                "RedirectUrl",
                "LoginErrorMessage",
                "ExternalLogin",
                "TwoFactorRendered",
                "SecretQuestionRendered",
            )
            if k in fields
        },
    }


def catalog(response):
    """Resolve the portal meter key anew and submit all nine columns."""
    (html,) = (
        x["Value"]
        for x in json.loads(response)["AjaxResults"]
        if "/Usage/Download" in str(x["Value"])
    )
    html = html.split('id="downloadOptions"', 1)[1].split("</form>", 1)[0]
    labels = re.findall(
        r'for="Meters_(\d+)__Selected">\s*Meter #([A-Za-z0-9-]+)\s+\(Electric\)', html
    )
    meters = {num: index for index, num in labels}
    if (
        not meters
        or len(meters) != len(labels)
        or len(set(meters.values())) != len(labels)
    ):
        raise ValueError("Ambiguous electric meter list")
    fields = Inputs(html).values
    if TOKEN not in fields or 'value="3">15-Minute' not in html:
        raise ValueError("Unrecognized form")
    fields.update(
        SelectedFormat="2",
        SelectedInterval="3",
        SelectedUsageType="1",
        SelectedServiceType="1",
    )
    for i in range(9):
        fields[f"ColumnOptions[{i}].Checked"] = "true"
    return fields, meters


def selection(fields, meters, meter=None):
    """Use only the current session’s electric meter indices."""
    fields = {
        k: v
        for k, v in fields.items()
        if not (k.startswith("Meters[") and k.endswith(".Selected"))
    }
    if meter is not None and meter not in meters:
        raise ValueError("Meter missing")
    for number, index in meters.items():
        if meter is None or meter == number:
            fields[f"Meters[{index}].Selected"] = "true"
    return fields


def download(response, meter):
    return selection(*catalog(response), meter)
