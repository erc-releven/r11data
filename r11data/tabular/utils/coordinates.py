"""Pydantic-based Coordinate resolvers for Pleiades, GeoNames and Wikidata services."""

import json
from decimal import Decimal
from functools import cached_property

import httpx
import stamina
from pydantic import AnyUrl, BaseModel, ConfigDict, TypeAdapter, computed_field
from pydantic_extra_types.coordinate import Coordinate
from sparqlx import SPARQLWrapper

_HEADERS = {"User-Agent": "r11data (https://github.com/erc-releven/r11data)"}


@stamina.retry(on=httpx.HTTPError, attempts=4)
def _get_json(url: str) -> dict:
    response = httpx.get(url, headers=_HEADERS, follow_redirects=True, timeout=30)
    response.raise_for_status()
    return response.json()


class _RemoteServiceCoordinates(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: AnyUrl

    @computed_field
    @property
    def id(self) -> str:
        return str(self.url).split("/")[-1]


class PleiadesCoordinates(_RemoteServiceCoordinates):
    @cached_property
    def _record(self) -> dict:
        return _get_json(f"https://pleiades.stoa.org/places/{self.id}/json")

    @computed_field
    @property
    def coordinates(self) -> Coordinate | list[Coordinate] | None:
        """The first listed location, which can be a point, a line or an area."""
        if not (features := self._record.get("features")):
            return None
        if not (geometry := features[0].get("geometry")):
            return None
        if not (coordinates := geometry.get("coordinates")):
            return None

        def _get_coordinates(coordinates):
            if isinstance(coordinates[0], int | float):
                longitude, latitude = coordinates[:2]
                return Coordinate(latitude=latitude, longitude=longitude)  # pyright: ignore
            return [_get_coordinates(coordinate) for coordinate in coordinates]

        return _get_coordinates(coordinates)

    @computed_field
    @property
    def representative_point(self) -> Coordinate | None:
        """The point Pleiades gives for the place as a whole"""
        if not (point := self._record.get("reprPoint")):
            return None
        longitude, latitude = point
        return Coordinate(latitude=latitude, longitude=longitude)  # pyright: ignore


class GeoNamesCoordinates(_RemoteServiceCoordinates):
    @computed_field
    @property
    def coordinates(self) -> Coordinate | None:
        sparql_wrapper = SPARQLWrapper.from_rdf_source(
            f"https://www.geonames.org/{self.id}/about.rdf"
        )

        result = sparql_wrapper.query(
            """
            prefix wgs: <http://www.w3.org/2003/01/geo/wgs84_pos#>

            select ?latitude ?longitude
            where {
                [
                   wgs:lat ?latitude ;
                   wgs:long ?longitude
                ]
            }
            """,
            convert=True,
        )

        if result and (coordinates := result[0]):
            return Coordinate(
                **{k: float(v) for k, v in coordinates.items()}
            )  # float-cast values
        return None


class WikidataCoordinates(_RemoteServiceCoordinates):
    @computed_field
    @property
    def coordinates(self) -> Coordinate | None:
        record = _get_json(
            f"https://www.wikidata.org/wiki/Special:EntityData/{self.id}.json"
        )
        claims = record["entities"][self.id]["claims"]
        if not (coordinate_claims := claims.get("P625")):
            return None
        value = coordinate_claims[0]["mainsnak"]["datavalue"]["value"]
        return Coordinate(latitude=value["latitude"], longitude=value["longitude"])  # pyright: ignore


def serialize_coordinates(coordinate: Coordinate) -> str:
    ta = TypeAdapter(dict[str, Coordinate])
    return ta.dump_json({"coordinates": coordinate}).decode()


def _wkt_number(value: float | str) -> str:
    """Remove extraneous zeroes from coordinate numbers"""
    number = format(Decimal(repr(float(value))), "f").removesuffix(".0")
    return "0" if number == "-0" else number


def point_wkt(coordinates_json: str) -> str:
    """Return the WKT of a JSON-serialized point, for use in a URI hash"""
    data = json.loads(coordinates_json)["coordinates"]
    return f"POINT({_wkt_number(data['longitude'])} {_wkt_number(data['latitude'])})"
