"""Lancer : uv run python tests/test_client.py

1. Hors identifiants : construit chaque requête V4 sans l'envoyer (seul le WSDL public est téléchargé) et la valide
   contre les XSD officiels (tests/xsd/v4) ; vérifie aussi le nonce et l'en-tête BodyIdentity.
2. En ligne, si EUDR_USERNAME et EUDR_PASSWORD sont définis : echo, submit, get, withdraw sur l'acceptance.
   EUDR_OPERATOR_ACCESS_IDENTIFIER est optionnel.
"""
import copy
import json
import os
import pathlib
import sys
from datetime import datetime

from lxml import etree

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eudr_client import Environment, EudrClient, EudrDueDiligenceStatementClient, Mode  # noqa: E402
from eudr_models import (  # noqa: E402
    AmendDdsRequest, GetDdsByInternalReferenceRequest, GetDdsRequest, SubmitDdsRequest, TestEchoRequest,
    WithdrawDdsRequest, from_dict, to_dict,
)

XSD = ROOT / "tests" / "xsd" / "v4"
FIXTURES = json.loads((ROOT / "tests" / "payloads.json").read_text())
SUBMIT = FIXTURES["dueDiligenceStatementV4"]["submitDds"]
UUID = "7ba034e0-23d2-4fb8-9803-c5af67d2adde"
NS = {
    "soap": "http://schemas.xmlsoap.org/soap/envelope/",
    "wsse": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd",
    "body": "http://ec.europa.eu/tracesnt/body/v4",
}


def build(service: EudrDueDiligenceStatementClient, operation: str, request) -> etree._Element:
    """Enveloppe exacte que _call() enverrait, WS-Security compris, sans la poster."""
    return service.client.create_message(
        service.client.service, operation, **to_dict(request), _soapheaders=service.soap_headers())


def assert_valid(element: etree._Element, xsd: str) -> None:
    schema = etree.XMLSchema(etree.parse(str(XSD / xsd)))
    doc = etree.ElementTree(copy.deepcopy(element))
    assert schema.validate(doc), "\n".join(str(e) for e in schema.error_log)


def offline() -> None:
    service = EudrDueDiligenceStatementClient("dummy-user", "dummy-password", Environment.ACCEPTANCE)
    furniture = copy.deepcopy(SUBMIT)
    furniture["statement"]["commodities"][0]["hsHeading"] = "940360"
    cases = {
        "submitDds": ("submitDds", from_dict(SubmitDdsRequest, SUBMIT)),
        "submitDds hors bois": ("submitDds", from_dict(SubmitDdsRequest, furniture)),
        "amendDds": ("amendDds", from_dict(AmendDdsRequest, {"uuid": UUID, "statement": SUBMIT["statement"]})),
        "withdrawDds": ("withdrawDds", WithdrawDdsRequest(uuid=UUID)),
        "getDds": ("getDds", GetDdsRequest(uuidList=[UUID, "9f0ebccd-5fc0-4321-b93a-c732efda7a46"])),
        "getDdsByInternalReference": ("getDdsByInternalReference", GetDdsByInternalReferenceRequest(internalReference="TEST-V4")),
    }
    for name, (operation, request) in cases.items():
        envelope = build(service, operation, request)
        body = envelope.find("soap:Body", NS)
        assert_valid(body[0], "due-diligence-statement-v4.xsd")
        print(f"  schéma OK : {name}")

    envelope = build(service, "withdrawDds", WithdrawDdsRequest(uuid=UUID))
    assert envelope.find(".//body:BodyIdentity", NS) is None, "BodyIdentity envoyé sans identifiant opérateur"
    assert envelope.find(".//wsse:Security/{*}Timestamp", NS) is not None
    nonces = {build(service, "withdrawDds", WithdrawDdsRequest(uuid=UUID)).findtext(".//wsse:Nonce", namespaces=NS) for _ in range(2)}
    assert len(nonces) == 2 and None not in nonces, "nonce absent ou réutilisé"

    service.operator_access_identifier = "OPAI-TEST-1"
    identity = build(service, "withdrawDds", WithdrawDdsRequest(uuid=UUID)).find(".//body:BodyIdentity", NS)
    assert identity is not None and "".join(identity.itertext()) == "OPAI-TEST-1"
    assert_valid(identity, "body-v4.xsd")
    print("  en-têtes OK : Timestamp, nonce neuf, BodyIdentity")


def online() -> None:
    username, password = os.environ.get("EUDR_USERNAME"), os.environ.get("EUDR_PASSWORD")
    if not username or not password:
        print("  ignoré : EUDR_USERNAME / EUDR_PASSWORD non définis")
        return
    client = EudrClient(username, password, Environment.ACCEPTANCE, os.environ.get("EUDR_OPERATOR_ACCESS_IDENTIFIER") or None)

    echo = client.get_client(Mode.ECHO).test_echo(TestEchoRequest(query=FIXTURES["echo"]["testEcho"]["query"]))
    assert "hello from demo" in echo.status, echo
    print("  echo OK")

    dds = client.get_client(Mode.DUE_DILIGENCE_STATEMENT_V4)
    request = from_dict(SubmitDdsRequest, SUBMIT)
    request.statement.internalReferenceNumber = "TEST-V4-" + datetime.now().strftime("%Y%m%d%H%M%S")
    uuid = dds.submit_dds(request).uuid
    assert len(uuid) == 36, uuid
    print(f"  submitDds OK : {uuid}")

    overview = dds.get_dds(GetDdsRequest(uuidList=[uuid])).ddsOverviewList
    assert len(overview) == 1 and overview[0].uuid == uuid and isinstance(overview[0].status, str), overview
    print(f"  getDds OK : {overview[0].status}")

    withdrawn = dds.withdraw_dds(WithdrawDdsRequest(uuid=uuid))
    # CANCELLED si la DDS n'était pas encore AVAILABLE (schéma V4 : annulée avant mise à disposition), WITHDRAWN sinon.
    assert withdrawn.uuid == uuid and withdrawn.status in ("WITHDRAWN", "CANCELLED"), withdrawn
    print(f"  withdrawDds OK : {withdrawn.status}")


if __name__ == "__main__":
    print("Requêtes (sans envoi) :")
    offline()
    print("Acceptance (en ligne) :")
    online()
    print("OK")
