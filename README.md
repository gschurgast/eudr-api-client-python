# EUDR API SOAP Client (Python)

Portage Python de `eudr-api-client` (PHP) : client SOAP typé pour les services EUDR de l'UE (TRACES).

- `eudr_models.py` : enums, DTO (dataclasses), validation GeoJSON, `to_dict` / `from_dict` (stdlib seule).
- `eudr_client.py` : `Environment`, `Mode`, `EudrEchoClient`, `EudrDueDiligenceStatementClient` (V4), façade `EudrClient`.
  WS-Security UsernameToken PasswordDigest + Timestamp 60 s, en-têtes `WebServiceClientId` et `BodyIdentity`. Basé sur `zeep`.

Seul le rôle `OPERATOR` est supporté. `getDdsByIdentifiers` n'est pas exposé (le schéma V4 indique qu'il renvoie toujours `NotFoundException`).

## Installation et tests

```bash
uv sync
python3 tests/test_models.py                       # modèles, hors ligne
uv run python tests/test_client.py                 # requêtes validées contre les XSD V4 (aucun identifiant envoyé)
set -a; source .env; set +a; uv run python tests/test_client.py   # + appels réels sur l'acceptance
```

`.env` (jamais versionné, modèle : `.env.dist`) : `EUDR_USERNAME`, `EUDR_PASSWORD`, et `EUDR_OPERATOR_ACCESS_IDENTIFIER` (l'identifiant de l'opérateur utilisé par les tests) si l'utilisateur API est rattaché à plusieurs opérateurs.

## Déclarer pour plusieurs opérateurs

Le même nom d'utilisateur et la même clé servent pour tous les opérateurs de l'utilisateur API. L'opérateur pour lequel agit un appel est choisi par son Web Service Access Identifier, un par opérateur (`EUDR_OAI_VENTE_UNIQUE`, `EUDR_OAI_CAFOM_DISTRIBUTION`) :

```python
vu = EudrClient(user, key, Environment.PRODUCTION, operator_access_identifier=os.environ["EUDR_OAI_VENTE_UNIQUE"])
cafom = EudrClient(user, key, Environment.PRODUCTION, operator_access_identifier=os.environ["EUDR_OAI_CAFOM_DISTRIBUTION"])
```

Où trouver l'identifiant : EUDR Information System > Directory > Operators > [opérateur] > Operator Identifiers.
S'il n'apparaît pas (opérateur créé avant la fonctionnalité), le demander au support EUDR, SANTE-TRACES@ec.europa.eu,
objet « EUDR API — Web Service Access Identifier request ».
Référence : [Operator API Reference](https://eudr.webcloud.ec.europa.eu/tracesnt/help/eudr-documentation/operator/index.html).

## Usage

```python
import os
from eudr_client import Environment, EudrClient, Mode
from eudr_models import GetDdsRequest, SubmitDdsRequest, TestEchoRequest, WithdrawDdsRequest, from_dict

client = EudrClient(os.environ["EUDR_USERNAME"], os.environ["EUDR_PASSWORD"], Environment.ACCEPTANCE)

client.get_client(Mode.ECHO).test_echo(TestEchoRequest(query="My test query")).status

dds = client.get_client(Mode.DUE_DILIGENCE_STATEMENT_V4)
uuid = dds.submit_dds(from_dict(SubmitDdsRequest, payload)).uuid      # payload : voir tests/payloads.json
overview = dds.get_dds(GetDdsRequest(uuidList=[uuid])).ddsOverviewList[0]
# overview.status, overview.referenceNumber, overview.verificationNumber
dds.withdraw_dds(WithdrawDdsRequest(uuid=uuid))
```

Les erreurs du service remontent en `zeep.exceptions.Fault` (équivalent de `SoapFault`).
