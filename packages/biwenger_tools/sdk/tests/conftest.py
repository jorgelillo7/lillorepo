import json
import os

import pytest
import requests_mock

from packages.biwenger_tools.sdk.biwenger import BiwengerClient

from .constants import (
    TEST_ACCOUNT_URL,
    TEST_EMAIL,
    TEST_LEAGUE_ID,
    TEST_LOGIN_URL,
    TEST_PASSWORD,
)


@pytest.fixture
def load_json_fixture():
    def _loader(filename):
        file_path = os.path.join(os.path.dirname(__file__), "data", filename)
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)

    return _loader


@pytest.fixture
def biwenger_client_authenticated(load_json_fixture):
    """An authenticated Biwenger client against mocked login and account calls."""
    with requests_mock.Mocker() as m:
        login_data = load_json_fixture("login_response.json")
        account_data = load_json_fixture("account_response.json")
        m.post(TEST_LOGIN_URL, json=login_data, status_code=200)
        m.get(TEST_ACCOUNT_URL, json=account_data, status_code=200)
        return BiwengerClient(
            TEST_EMAIL, TEST_PASSWORD, TEST_LOGIN_URL, TEST_ACCOUNT_URL, TEST_LEAGUE_ID
        )
