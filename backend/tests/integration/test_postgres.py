import os

import pytest

from app.db.session import check_database


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION_TESTS") != "1",
    reason="PostgreSQL integration service is not enabled",
)
def test_postgresql_connection_and_query() -> None:
    check_database()
