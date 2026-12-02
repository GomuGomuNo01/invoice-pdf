import copy
import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from starlette.applications import Starlette  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from webapp import api  # noqa: E402

FACTURE = {
    "invoiceNumber": "558-00178",
    "invoiceDate": "2026-11-27",
    "paymentTermsDays": 14,
    "client": {"name": "AMBASSADE DU LIBERIA", "addressLines": ["12 Place du Général Catroux", "75016 PARIS"]},
    "lines": [
        {"description": "Développement", "quantity": 5, "unit": "jour", "unitPrice": 250},
        {"description": "CABLE", "quantity": 20, "unit": "Mètre", "unitPrice": 7.5},
    ],
    "notes": "Paiement par virement.",
}


@pytest.fixture
def facture():
    return copy.deepcopy(FACTURE)


@pytest.fixture
def client():
    from facture.limites import LimiteDebit

    api.LIMITE_DEBIT = LimiteDebit(1000)
    app = Starlette(routes=api.creer_routes(), middleware=api.creer_middlewares())
    return TestClient(app)


def texte_pdf(octets: bytes) -> str:
    from pypdf import PdfReader

    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(octets)).pages)
