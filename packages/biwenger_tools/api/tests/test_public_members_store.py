"""Tests for `public_members_store.remember_pending`."""

from unittest.mock import patch

from packages.biwenger_tools.api.logic import public_members_store as store


def test_a_stranger_writing_again_costs_no_write():
    known = [{"chat_id": 5, "title": "Bar"}, {"chat_id": 6, "title": "Otro"}]
    with patch.object(store, "fs") as fs:
        fs.get_document.return_value = {"pending": known}
        store.remember_pending(5, "Bar")
        fs.set_document.assert_not_called()

        store.remember_pending(6, "Otro")
        written = fs.set_document.call_args.args[2]["pending"]
    assert [e["chat_id"] for e in written] == [6, 5]
