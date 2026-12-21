"""Lancer : python3 tests/test_models.py (stdlib, hors ligne)."""
import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from eudr_models import (  # noqa: E402
    ActivityType, DdsOverviewResponse, Geometry, GeometryTypeEnum, SubmitDdsRequest, SubmitDdsResponse, from_dict, to_dict,
)

FIXTURE = json.loads((pathlib.Path(__file__).parent / "payloads.json").read_text())["dueDiligenceStatementV4"]["submitDds"]


def main() -> None:
    req = from_dict(SubmitDdsRequest, FIXTURE)
    assert req.statement.activityType is ActivityType.IMPORT
    commodity = req.statement.commodities[0]
    assert commodity.descriptors.goodsMeasure.netWeight == 5.0
    assert commodity.producers[0].geometryGeojson.features[0].geometry.type is GeometryTypeEnum.POLYGON

    # Aller : GeoJSON en octets JSON, properties reste un objet, None omis.
    out = to_dict(req)
    geo = out["statement"]["commodities"][0]["producers"][0]["geometryGeojson"]
    assert isinstance(geo, bytes) and b'"properties":{}' in geo
    assert "position" not in out["statement"]["commodities"][0]

    # Retour : la chaîne GeoJSON se réhydrate, aller-retour stable.
    assert to_dict(from_dict(SubmitDdsRequest, out)) == out

    # Code SH hors bois accepté (V4).
    furniture = copy.deepcopy(FIXTURE)
    furniture["statement"]["commodities"][0]["hsHeading"] = "940360"
    assert from_dict(SubmitDdsRequest, furniture).statement.commodities[0].hsHeading == "940360"

    # Polygone non fermé rejeté.
    open_ring = copy.deepcopy(FIXTURE)
    open_ring["statement"]["commodities"][0]["producers"][0]["geometryGeojson"]["features"][0]["geometry"]["coordinates"][0].pop()
    try:
        from_dict(SubmitDdsRequest, open_ring)
        raise AssertionError("anneau ouvert accepté")
    except ValueError as e:
        assert "closed" in str(e)

    # Point mal formé rejeté, multipolygone valide accepté.
    for bad in ([1.0], [1.0, 2.0, 3.0]):
        try:
            Geometry(GeometryTypeEnum.POINT, bad).validate()
            raise AssertionError("point invalide accepté")
        except ValueError:
            pass
    ring = [[0, 0], [1, 0], [1, 1], [0, 0]]
    Geometry(GeometryTypeEnum.MULTIPOLYGON, [[ring], [ring]]).validate()

    # Réponse fictive façon getDds, champs inconnus ignorés.
    resp = from_dict(DdsOverviewResponse, {"ddsOverviewList": [{"uuid": "u1", "status": "AVAILABLE", "version": 2, "extra": 1}]})
    assert resp.ddsOverviewList[0].status == "AVAILABLE" and resp.ddsOverviewList[0].version == 2

    # Réponse déballée par zeep (un seul champ) : rangée dans le premier champ.
    assert from_dict(SubmitDdsResponse, "u1").uuid == "u1"
    assert from_dict(DdsOverviewResponse, [{"uuid": "u2"}]).ddsOverviewList[0].uuid == "u2"

    print("OK")


if __name__ == "__main__":
    main()
