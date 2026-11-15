import pytest
from synthetic import synthetic_bank

__all__ = ["synthetic_bank"]


@pytest.fixture(name="synthetic_bank")
def synthetic_bank_fixture():
    return synthetic_bank()
