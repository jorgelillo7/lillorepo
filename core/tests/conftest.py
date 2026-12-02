from unittest.mock import MagicMock

import pytest

# --- Fixtures para utils.py ---


@pytest.fixture
def mock_filesystem(tmp_path):
    """
    Fixture que simula un sistema de archivos en un directorio temporal.
    'tmp_path' es una fixture de pytest que crea un directorio temporal seguro.
    """

    def _create_mock_file(filename, content):
        file_path = tmp_path / filename
        file_path.write_text(content)
        return str(file_path)

    return _create_mock_file


@pytest.fixture
def mock_google_drive_service():
    """
    Fixture que simula el servicio de Google Drive.
    """
    service = MagicMock()
    files_mock = MagicMock()
    service.files.return_value = files_mock
    list_mock = files_mock.list
    execute_mock = list_mock.return_value
    execute_mock.execute.return_value = {}
    return service


# --- Fixtures para google_services.py ---


@pytest.fixture
def mock_google_service():
    """Fixture que devuelve un mock de un servicio de la API de Google."""
    return MagicMock()


@pytest.fixture
def mock_sheets_service():
    """Fixture que devuelve un mock de un servicio de la API de Google Sheets."""
    service = MagicMock()
    return service
