"""Portage Python (3.9+, stdlib seule) des DTO, enums et de la sérialisation de eudr-api-client (PHP)."""
import dataclasses
import json
import typing
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union


class ActivityType(str, Enum):
    IMPORT = "IMPORT"
    EXPORT = "EXPORT"
    DOMESTIC = "DOMESTIC"


class GeometryTypeEnum(str, Enum):
    POINT = "Point"
    MULTIPOINT = "MultiPoint"
    LINESTRING = "LineString"
    MULTILINESTRING = "MultiLineString"
    POLYGON = "Polygon"
    MULTIPOLYGON = "MultiPolygon"


class WoodHeading(str, Enum):
    FUEL_WOOD_4401 = "4401"
    WOOD_CHARCOAL_4402 = "4402"
    WOOD_IN_ROUGH_4403 = "4403"
    HOOPWOOD_AND_POLES_4404 = "4404"
    WOOD_WOOL_FLOUR_4405 = "4405"
    RAILWAY_SLEEPERS_4406 = "4406"
    SAWN_OR_CHIPPED_LENGTHWISE_4407 = "4407"
    SHEETS_FOR_VENEERING_4408 = "4408"
    WOOD_SHAPED_CONTINUOUSLY_4409 = "4409"
    PARTICLE_BOARD_4410 = "4410"
    FIBREBOARD_4411 = "4411"
    PLYWOOD_VENEERED_4412 = "4412"
    DENSIFIED_WOOD_4413 = "4413"
    WOODEN_FRAMES_4414 = "4414"
    COOPERAGE_PRODUCTS_4416 = "4416"
    WOODEN_TOOL_BODIES_4417 = "4417"
    JOINERY_AND_CARPENTRY_4418 = "4418"
    TABLEWARE_AND_KITCHENWARE_4419 = "4419"
    WOOD_MARQUETRY_INLAID_4420 = "4420"
    OTHER_ARTICLES_OF_WOOD_4421 = "4421"


# --- GeoJSON -----------------------------------------------------------------

def _check_point(p: Any) -> None:
    if not isinstance(p, (list, tuple)) or len(p) != 2:
        raise ValueError("Invalid coordinates: expected [lon, lat]")


def _check_points(coords: list) -> None:
    for p in coords:
        _check_point(p)


def _check_rings(coords: list, closed: bool) -> None:
    for ring in coords:
        _check_points(ring)
        if closed and ring and list(ring[0]) != list(ring[-1]):
            raise ValueError("Invalid Polygon: first and last coordinates must be identical (ring must be closed).")


@dataclass
class Geometry:
    type: GeometryTypeEnum = GeometryTypeEnum.POLYGON
    coordinates: list = field(default_factory=list)

    def validate(self) -> None:
        t = self.type
        if t is GeometryTypeEnum.POINT:
            _check_point(self.coordinates)
        elif t in (GeometryTypeEnum.MULTIPOINT, GeometryTypeEnum.LINESTRING):
            _check_points(self.coordinates)
        elif t in (GeometryTypeEnum.MULTILINESTRING, GeometryTypeEnum.POLYGON):
            _check_rings(self.coordinates, closed=t is GeometryTypeEnum.POLYGON)
        else:  # MULTIPOLYGON
            for polygon in self.coordinates:
                _check_rings(polygon, closed=True)


@dataclass
class Feature:
    geometry: Geometry
    # ponytail: dict libre au lieu de PropertiesType (gjid/godina/... venaient de l'exemple croate) ; GeoJSON n'impose rien.
    properties: Dict[str, Any] = field(default_factory=dict)
    type: str = "Feature"


@dataclass
class GeometryGeojson:
    features: List[Feature] = field(default_factory=list)
    type: str = "FeatureCollection"

    def validate(self) -> None:
        for f in self.features:
            f.geometry.validate()


# --- Types partagés ----------------------------------------------------------

@dataclass
class GoodsMeasure:
    netWeight: Optional[float] = None
    volume: Optional[float] = None
    supplementaryUnit: Optional[float] = None
    supplementaryUnitQualifier: Optional[str] = None
    percentageEstimationOrDeviation: Optional[float] = None


@dataclass
class Descriptors:
    descriptionOfGoods: Optional[str] = None
    goodsMeasure: Optional[GoodsMeasure] = None


@dataclass
class SpeciesInfo:
    scientificName: Optional[str] = None
    commonName: Optional[str] = None


@dataclass
class Producer:
    country: Optional[str] = None
    name: Optional[str] = None
    # Sérialisé en JSON (octets UTF-8, xs:base64Binary : zeep encode en base64) ; validé à l'aller et au retour.
    geometryGeojson: Optional[GeometryGeojson] = None


# --- V4 ----------------------------------------------------------------------

@dataclass
class DdsCommodity:
    """V4 accepte tout code SH de 2 à 10 chiffres, pas seulement WoodHeading."""
    descriptors: Descriptors
    hsHeading: str
    position: Optional[int] = None
    speciesInfo: Optional[List[SpeciesInfo]] = None
    producers: Optional[List[Producer]] = None


@dataclass
class DueDiligenceStatement:
    internalReferenceNumber: Optional[str] = None
    activityType: ActivityType = ActivityType.IMPORT
    countryOfActivity: Optional[str] = None
    borderCrossCountry: Optional[str] = None
    comment: Optional[str] = None
    commodities: List[DdsCommodity] = field(default_factory=list)
    geoLocationConfidential: bool = False


@dataclass
class CommunicationToOperator:
    date: Optional[datetime] = None
    content: Optional[str] = None


@dataclass
class Overview:
    uuid: str = ""
    internalReferenceNumber: Optional[str] = None
    referenceNumber: Optional[str] = None
    referenceNumberInfo: Optional[str] = None
    verificationNumber: Optional[str] = None
    status: Optional[str] = None
    rejectionReason: Optional[str] = None
    communicationToOperator: Optional[CommunicationToOperator] = None
    date: Optional[datetime] = None
    updatedBy: Optional[str] = None
    version: Optional[int] = None


@dataclass
class SubmitDdsRequest:
    """Seul le rôle OPERATOR est supporté (REPRESENTATIVE_OPERATOR exige un bloc representedOperator)."""
    statement: DueDiligenceStatement
    operatorRole: str = "OPERATOR"


@dataclass
class AmendDdsRequest:
    uuid: str
    statement: DueDiligenceStatement


@dataclass
class WithdrawDdsRequest:
    uuid: str


@dataclass
class GetDdsRequest:
    uuidList: List[str] = field(default_factory=list)  # 100 UUID max par appel


@dataclass
class GetDdsByInternalReferenceRequest:
    internalReference: str


@dataclass
class SubmitDdsResponse:
    uuid: str = ""


@dataclass
class DdsModificationResponse:
    """Réponse de amendDds et withdrawDds."""
    uuid: str = ""
    status: Optional[str] = None


@dataclass
class DdsOverviewResponse:
    """Réponse de getDds et getDdsByInternalReference."""
    ddsOverviewList: List[Overview] = field(default_factory=list)


@dataclass
class TestEchoRequest:
    query: str


@dataclass
class TestEchoResponse:
    status: str = ""


# --- Sérialisation (remplace JMS Serializer) ---------------------------------

def to_dict(obj: Any, _in_geojson: bool = False) -> Any:
    """Équivalent de toArray() : clés camelCase, None omis, enums en valeur, GeoJSON en octets JSON."""
    if isinstance(obj, GeometryGeojson) and not _in_geojson:
        obj.validate()
        # properties reste un objet {} : pas besoin du cast (object) du PHP, json.dumps ne le transforme pas en [].
        return json.dumps(to_dict(obj, True), separators=(",", ":"), ensure_ascii=False).encode()
    if dataclasses.is_dataclass(obj):
        return {f.name: to_dict(v, _in_geojson) for f in dataclasses.fields(obj) if (v := getattr(obj, f.name)) is not None}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, list):
        return [to_dict(v, _in_geojson) for v in obj]
    return obj


T = typing.TypeVar("T")


def from_dict(cls: typing.Type[T], data: Any) -> T:
    """Équivalent de fromSoap()/fromArray() : hydrate récursivement depuis un dict (fixture JSON, réponse zeep sérialisée).

    Un résultat non-dict (zeep déballe les réponses à un seul champ) est rangé dans le premier champ de cls.
    """
    if not isinstance(data, dict) and dataclasses.is_dataclass(cls):
        data = {dataclasses.fields(cls)[0].name: data}
    return _build(cls, data)


def _build(tp: Any, data: Any) -> Any:
    if data is None:
        return None
    origin = typing.get_origin(tp)
    if origin is Union:  # Optional[X]
        return _build(next(a for a in typing.get_args(tp) if a is not type(None)), data)
    if origin in (list, List):
        (item,) = typing.get_args(tp)
        return [_build(item, v) for v in data]
    if tp is GeometryGeojson:
        if isinstance(data, (str, bytes)):
            data = json.loads(data)
        geo = _build_dataclass(tp, data)
        geo.validate()
        return geo
    if dataclasses.is_dataclass(tp):
        return _build_dataclass(tp, data)
    if isinstance(tp, type) and issubclass(tp, Enum):
        return tp(data)
    if tp is float and isinstance(data, int):
        return float(data)
    return data


def _build_dataclass(cls: Any, data: Dict[str, Any]) -> Any:
    hints = typing.get_type_hints(cls)
    names = {f.name for f in dataclasses.fields(cls)}
    # ponytail: clés inconnues ignorées, comme JMS par défaut.
    return cls(**{k: _build(hints[k], v) for k, v in data.items() if k in names})
