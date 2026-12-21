"""Clients SOAP EUDR (portage de src/Services et des enums EnvironmentEnum / ModeEnum du client PHP).

zeep remplace ext-soap + WSE-PHP : il lit le WSDL, ordonne les éléments selon le schéma et pose WS-Security.
"""
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, Optional, Type, TypeVar

import requests
import zeep
from zeep.helpers import serialize_object
from zeep.transports import Transport
from zeep.wsse import utils as wsse_utils
from zeep.wsse.username import UsernameToken

from eudr_models import (
    AmendDdsRequest, DdsModificationResponse, DdsOverviewResponse, GetDdsByInternalReferenceRequest, GetDdsRequest,
    SubmitDdsRequest, SubmitDdsResponse, TestEchoRequest, TestEchoResponse, WithdrawDdsRequest, from_dict, to_dict,
)

USER_AGENT = "EUDR-Python-SoapClient/1.0"


class Environment(str, Enum):
    PRODUCTION = "production"
    ACCEPTANCE = "acceptance"

    @property
    def base_host(self) -> str:
        return {
            Environment.PRODUCTION: "https://eudr.webcloud.ec.europa.eu",
            Environment.ACCEPTANCE: "https://acceptance.eudr.webcloud.ec.europa.eu",
        }[self]

    def url(self, path: str) -> str:
        return self.base_host + "/" + path.lstrip("/")

    @property
    def web_service_client_id(self) -> str:
        return {Environment.ACCEPTANCE: "eudr-test", Environment.PRODUCTION: "eudr-repository"}[self]


class Mode(str, Enum):
    ECHO = "echo"
    DUE_DILIGENCE_STATEMENT_V4 = "due_diligence_statement_v4"

    @property
    def path(self) -> str:
        return {
            Mode.ECHO: "/tracesnt/ws/EudrEchoService?wsdl",
            Mode.DUE_DILIGENCE_STATEMENT_V4: "/tracesnt/ws/EUDRDueDiligenceStatementServiceV4?wsdl",
        }[self]


class _UsernameTokenWithTimestamp(UsernameToken):
    """UsernameToken PasswordDigest + wsu:Timestamp de 60 s, recréés à chaque appel (nonce à usage unique, timestamp qui expire)."""

    def apply(self, envelope, headers):
        envelope, headers = super().apply(envelope, headers)  # nonce et Created neufs à chaque appel
        now = datetime.now(timezone.utc).replace(microsecond=0)
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        timestamp = wsse_utils.WSU.Timestamp(
            wsse_utils.WSU.Created(now.strftime(fmt)),
            wsse_utils.WSU.Expires((now + timedelta(seconds=60)).strftime(fmt)),
        )
        wsse_utils.get_security_header(envelope).insert(0, timestamp)  # même ordre que WSE-PHP : Timestamp puis UsernameToken
        return envelope, headers


R = TypeVar("R")


class BaseSoapService:
    mode: Mode

    def __init__(self, username: str, password: str, environment: Environment = Environment.ACCEPTANCE):
        if not username or not password:
            raise ValueError("Missing EUDR credentials (username and password are required).")
        self.username = username
        self.password = password
        self.environment = environment
        self._client: Optional[zeep.Client] = None

    @property
    def client(self) -> zeep.Client:
        """Client zeep créé au premier appel (le WSDL est chargé à ce moment-là), puis réutilisé."""
        if self._client is None:
            session = requests.Session()
            session.headers["User-Agent"] = USER_AGENT
            self._client = zeep.Client(
                self.environment.url(self.mode.path),
                wsse=_UsernameTokenWithTimestamp(self.username, self.password, use_digest=True, zulu_timestamp=True),
                transport=Transport(session=session),
            )
        return self._client

    def soap_headers(self) -> Dict[str, Any]:
        return {"webServiceClientId": self.environment.web_service_client_id}

    def _call(self, operation: str, request: Any, response_cls: Type[R]) -> R:
        raw = getattr(self.client.service, operation)(**to_dict(request), _soapheaders=self.soap_headers())
        return from_dict(response_cls, serialize_object(raw, dict))


class EudrEchoClient(BaseSoapService):
    """Service d'écho : acceptance uniquement."""
    mode = Mode.ECHO

    def __init__(self, username: str, password: str, environment: Environment = Environment.ACCEPTANCE):
        if environment is not Environment.ACCEPTANCE:
            raise ValueError("This service is not allowed on PRODUCTION environment.")
        super().__init__(username, password, environment)

    def test_echo(self, request: TestEchoRequest) -> TestEchoResponse:
        return self._call("testEcho", request, TestEchoResponse)


class EudrDueDiligenceStatementClient(BaseSoapService):
    """EUDRDueDiligenceStatementServiceV4. getDdsByIdentifiers est exclu : le schéma V4 indique qu'il renvoie toujours NotFoundException."""
    mode = Mode.DUE_DILIGENCE_STATEMENT_V4

    def __init__(self, username: str, password: str, environment: Environment = Environment.ACCEPTANCE,
                 operator_access_identifier: Optional[str] = None):
        super().__init__(username, password, environment)
        # Requis quand l'utilisateur API est rattaché à plusieurs opérateurs : choisit l'opérateur pour lequel on agit.
        self.operator_access_identifier = operator_access_identifier

    def soap_headers(self) -> Dict[str, Any]:
        headers = super().soap_headers()
        if self.operator_access_identifier:
            headers["bodyIdentity"] = {"OperatorAccessIdentifier": self.operator_access_identifier}
        return headers

    def submit_dds(self, request: SubmitDdsRequest) -> SubmitDdsResponse:
        return self._call("submitDds", request, SubmitDdsResponse)

    def amend_dds(self, request: AmendDdsRequest) -> DdsModificationResponse:
        return self._call("amendDds", request, DdsModificationResponse)

    def withdraw_dds(self, request: WithdrawDdsRequest) -> DdsModificationResponse:
        return self._call("withdrawDds", request, DdsModificationResponse)

    def get_dds(self, request: GetDdsRequest) -> DdsOverviewResponse:
        return self._call("getDds", request, DdsOverviewResponse)

    def get_dds_by_internal_reference(self, request: GetDdsByInternalReferenceRequest) -> DdsOverviewResponse:
        return self._call("getDdsByInternalReference", request, DdsOverviewResponse)


class EudrClient:
    """Façade : un client par mode, créé à la demande puis mis en cache."""

    def __init__(self, username: str, password: str, environment: Environment,
                 operator_access_identifier: Optional[str] = None):
        self.username = username
        self.password = password
        self.environment = environment
        self.operator_access_identifier = operator_access_identifier
        self._clients: Dict[Mode, BaseSoapService] = {}

    def get_client(self, mode: Mode) -> Any:
        if mode not in self._clients:
            if mode is Mode.ECHO:
                self._clients[mode] = EudrEchoClient(self.username, self.password, self.environment)
            else:
                self._clients[mode] = EudrDueDiligenceStatementClient(
                    self.username, self.password, self.environment, self.operator_access_identifier)
        return self._clients[mode]
