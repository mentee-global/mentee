from contextlib import ExitStack
from unittest.mock import patch

import pytest
from bson import ObjectId
from flask import Flask

from api.models import (
    Admin,
    DirectMessage,
    MenteeProfile,
    MentorProfile,
    PartnerProfile,
    Users,
)
from api.views import download


class Rows(list):
    def __call__(self, **filters):
        if "firebase_uid__nin" not in filters:
            return self
        excluded = filters["firebase_uid__nin"]
        return Rows(row for row in self if row.firebase_uid not in excluded)

    def filter(self, *args, **filters):
        if "id__in" in filters:
            return Rows(row for row in self if str(row.id) in filters["id__in"])
        return self

    def only(self, *fields):
        return self

    def no_cache(self):
        return self


@pytest.fixture(params=[("mentor", MentorProfile, 1), ("mentee", MenteeProfile, 2)])
def report(request, monkeypatch):
    monkeypatch.setenv("SMS_DELIVERY_ENABLED", "false")
    monkeypatch.setenv("IMGUR_KEY", "fixture")
    from api.views import appointment

    role, model, account_type = request.param
    first = model(id=ObjectId(), name="One", firebase_uid="one")
    second = model(id=ObjectId(), name="Two", firebase_uid="two")
    staff = model(id=ObjectId(), name="Staff", firebase_uid="admin")
    partner = PartnerProfile(
        organization="Partner", **{f"assign_{role}s": [{"id": str(first.id)}]}
    )
    outside = ObjectId()
    messages = [
        DirectMessage(sender_id=first.id, recipient_id=outside),
        DirectMessage(sender_id=first.id, recipient_id=outside),
        DirectMessage(sender_id=outside, recipient_id=first.id),
    ]

    def sheet(name, rows, columns, file_format):
        return [dict(zip(columns, row, strict=True)) for row in rows]

    monkeypatch.setattr(download, "generate_sheet", sheet)
    app = Flask(__name__)

    def export(ids=None):
        query = {"account_type": account_type}
        if ids is not None:
            query["ids"] = ids
        with app.test_request_context(query_string=query):
            return download.download_accounts_info.__wrapped__()

    with ExitStack() as stack:
        for collection, rows in [
            (model, [first, second, staff]),
            (Admin, [Admin(firebase_uid="admin")]),
            (DirectMessage, messages),
            (PartnerProfile, [partner]),
            (Users, []),
        ]:
            stack.enter_context(patch.object(collection, "objects", Rows(rows)))

        with app.test_request_context():
            view = getattr(appointment, f"get_{role}s_appointments")
            response, status = view.__wrapped__()
            assert status == 200
            yield response.get_json()["result"][f"{role}Data"], export


def test_table_and_export_match(report):
    table, export = report
    assert [row["name"] for row in table] == ["One", "Two"]
    rows = export()
    assert len(rows) == 2
    for profile, row, expected in zip(
        table, rows, [(2, 1, "Partner"), (0, 0, "")], strict=True
    ):
        assert (
            profile["total_sent_messages"],
            profile["total_received_messages"],
            profile["partner"],
        ) == expected
        assert (
            row["Total messages sent"],
            row["Total messages received"],
            row["Affiliated partner"],
        ) == expected
    assert export(table[0]["id"]) == rows[:1]


def test_empty_filter_exports_no_profiles(report):
    _, export = report
    assert export("") == []
