"""TripleGenerator for the Places sheet."""

import itertools
from collections.abc import Iterator

from lodkit import ttl
from lodkit.types import Triple as _Triple
from pydantic import AnyUrl
from r11data.tabular.models import Place
from r11data.tabular.sources import (
    geonames_json,
    pleiades_json,
    pleiades_points,
    wikidata_json,
)
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.coordinates import point_wkt, serialize_coordinates
from r11data.tabular.utils.rdf_utils import aaao, crm, lrm, mkuri, r11spec, star
from rdflib import RDF, RDFS, Literal, URIRef


class PlaceRDFConverter(_ModelRDFConverter[Place]):
    f11_pleiades_uri = URIRef("https://pleiades.stoa.org/")
    f11_geonames_uri = URIRef("https://www.geonames.org/")
    f11_wikidata_uri = URIRef("https://www.wikidata.org/")

    def base_triples(self) -> Iterator[_Triple]:
        return ttl(
            self.model.place_uri,
            (RDF.type, crm.E27_Site),
            (RDFS.label, self.model.reference_name),
        )

    def place_id_triples(self) -> Iterator[_Triple]:
        def _place_id_generator(
            place_id_uri: AnyUrl, place_id_service: URIRef
        ) -> Iterator[_Triple]:
            """Helper for generating Place ID assertions.

            place_id_uri is the place ID URI obtained from a service (Pleiades, Geonames, Wikidata).
            place_id_service is the Geo Data service (Pleiades, Geonames, Wikidata).
            """
            place_id_uri: URIRef = URIRef(str(place_id_uri))
            place_id_uri_str: str = str(place_id_uri)
            place_id_base: str = place_id_uri_str.split("/")[-1]

            return ttl(
                mkuri(
                    crm.E15_Identifier_Assignment,
                    self.model.reference_name,
                    place_id_service,
                ),
                (RDF.type, crm.E15_Identifier_Assignment),
                (crm.P140_assigned_attribute_to, self.model.place_uri),
                (crm.P14_carried_out_by, place_id_service),
                (
                    crm.P37_assigned,
                    ttl(
                        mkuri(
                            crm.E42_Identifier,
                            self.model.reference_name,
                            place_id_service,
                        ),
                        (RDF.type, crm.E42_Identifier),
                        (crm.P190_has_symbolic_content, place_id_base),
                    ),
                ),
            )

        if (pleiades_place_id_uri := self.model.pleiades_id) is not None:
            yield (self.f11_pleiades_uri, RDF.type, lrm.F11_Corporate_Body)
            yield from _place_id_generator(
                place_id_uri=pleiades_place_id_uri,
                place_id_service=self.f11_pleiades_uri,
            )

        if (geonames_place_id_uri := self.model.geonames_id) is not None:
            yield (self.f11_geonames_uri, RDF.type, lrm.F11_Corporate_Body)
            yield from _place_id_generator(
                place_id_uri=geonames_place_id_uri,
                place_id_service=self.f11_geonames_uri,
            )

        if (wikidata_place_id_uri := self.model.wikidata_id) is not None:
            yield (self.f11_wikidata_uri, RDF.type, lrm.F11_Corporate_Body)
            yield from _place_id_generator(
                place_id_uri=wikidata_place_id_uri,
                place_id_service=self.f11_wikidata_uri,
            )

    def part_of_place_triples(self) -> Iterator[_Triple]:
        if (incorporated_place := self.model.incorporates_place) is None:
            return

        incorporated_place_model = self.lookup(
            sheet=self.sheets.places,
            model=Place,
            column="Reference name",
            key=incorporated_place,
            strict=False,
        )

        if incorporated_place_model is None:
            return

        e13_crm_p89_uri = self.assertion_uri(
            "P89", self.model.place_uri, incorporated_place_model.place_uri
        )

        yield from ttl(
            e13_crm_p89_uri,
            (RDF.type, star.E13_crm_P89),
            (crm.P140_assigned_attribute_to, self.model.place_uri),
            (crm.P141_assigned, incorporated_place_model.place_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p89_uri)

    def place_type_triples(self) -> Iterator[_Triple]:
        if (place_type := self.model.place_type) is None:
            return

        place_type_uri = mkuri(r11spec.Place_Type, place_type)
        e17_uri = mkuri(
            crm.E17_Type_Assignment,
            self.model.place_uri,
            place_type_uri,
            self.authority_uri,
            self.passage_uri,
        )

        yield from ttl(
            e17_uri,
            (RDF.type, crm.E17_Type_Assignment),
            (crm.P41_classified, self.model.place_uri),
            (
                crm.P42_assigned,
                ttl(
                    place_type_uri,
                    (RDF.type, r11spec.Place_Type),
                    (RDFS.label, place_type),
                ),
            ),
        )

        ## todo: investigate
        # authority + passage triples
        yield from self.authority_passage_triples(e17_uri)

    def place_succession_triples(self) -> Iterator[_Triple]:
        if (place_succession := self.model.succeeds_place) is None:
            return

        place_succession_model = self.lookup(
            sheet=self.sheets.places,
            model=Place,
            column="Reference name",
            key=place_succession,
            strict=False,
        )

        if place_succession_model is None:
            return

        e13_spec_l3_uri = self.assertion_uri(
            "L3", self.model.place_uri, place_succession_model.place_uri
        )

        yield from ttl(
            e13_spec_l3_uri,
            (RDF.type, star.E13_spec_L3),
            (crm.P140_assigned_attribute_to, self.model.place_uri),
            (crm.P141_assigned, place_succession_model.place_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_spec_l3_uri)

    def place_population_triples(self) -> Iterator[_Triple]:
        if (population_group := self.model.had_population_group) is None:
            return

        population_uri = mkuri("Population label", population_group)
        e13_crm_p53_uri = self.assertion_uri(
            "P53", population_uri, self.model.place_uri
        )

        yield from ttl(
            e13_crm_p53_uri,
            (RDF.type, star.E13_crm_P53),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    population_uri,
                    (RDF.type, aaao.ZE37_Population),
                    (RDFS.label, population_group),
                ),
            ),
            (crm.P141_assigned, self.model.place_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p53_uri)

    def gazetteer_link_triples(self) -> Iterator[_Triple]:
        """Assert that a place is identical to its gazetteer entries."""
        for gazetteer_id in (
            self.model.pleiades_id,
            self.model.geonames_id,
            self.model.wikidata_id,
        ):
            if gazetteer_id is None:
                continue

            gazetteer_uri = URIRef(str(gazetteer_id))
            e13_so_id8_uri = self.assertion_uri(
                "ID8", self.model.place_uri, gazetteer_uri
            )

            yield from ttl(
                e13_so_id8_uri,
                (RDF.type, star.E13_so_ID8),
                (crm.P140_assigned_attribute_to, self.model.place_uri),
                (crm.P141_assigned, ttl(gazetteer_uri, (RDF.type, crm.E27_Site))),
            )

            yield from self.authority_passage_triples(e13_so_id8_uri)

    @staticmethod
    def _location_triples(
        site_uri: URIRef,
        coordinates_json: str,
        authority_uri: URIRef,
        point_json: str | None = None,
    ) -> Iterator[_Triple]:
        """Assert the coordinates of a site, via its spacetime volume.

        The location is identified by a point: `point_json` if given (needed if the
        coordinates are a line or an area), otherwise the coordinates themselves.
        """
        e92_uri = mkuri(crm.E92_Spacetime_Volume, site_uri, authority_uri)
        e53_uri = mkuri(crm.E53_Place, point_wkt(point_json or coordinates_json))

        yield from ttl(
            mkuri("P196", site_uri, e92_uri, authority_uri),
            (RDF.type, star.E13_crm_P196),
            (crm.P140_assigned_attribute_to, site_uri),
            (crm.P141_assigned, ttl(e92_uri, (RDF.type, crm.E92_Spacetime_Volume))),
            (crm.P14_carried_out_by, authority_uri),
        )

        yield from ttl(
            mkuri("P161", e92_uri, e53_uri, authority_uri),
            (RDF.type, star.E13_crm_P161),
            (crm.P140_assigned_attribute_to, e92_uri),
            (
                crm.P141_assigned,
                ttl(
                    e53_uri,
                    (RDF.type, crm.E53_Place),
                    (crm.P53i_is_former_or_current_location_of, site_uri),
                    (
                        crm.P168_place_is_defined_by,
                        Literal(coordinates_json, datatype=RDF.JSON),
                    ),
                ),
            ),
            (crm.P14_carried_out_by, authority_uri),
        )

    def location_triples(self) -> Iterator[_Triple]:
        """Generate the coordinates given in the sheet and in the gazetteers."""
        if (coordinates := self.model.location_coordinates) is not None:
            yield from self._location_triples(
                self.model.place_uri,
                serialize_coordinates(coordinates),
                self.model.service,
            )

        for gazetteer_id, gazetteer_json, gazetteer_agent in (
            (self.model.pleiades_id, pleiades_json, self.f11_pleiades_uri),
            (self.model.geonames_id, geonames_json, self.f11_geonames_uri),
            (self.model.wikidata_id, wikidata_json, self.f11_wikidata_uri),
        ):
            if coordinates_json := gazetteer_json.get(gazetteer_id):
                yield from self._location_triples(
                    URIRef(str(gazetteer_id)),
                    coordinates_json,
                    gazetteer_agent,
                    pleiades_points.get(gazetteer_id),
                )

    def temporal_existence_triples(self) -> Iterator[_Triple]:
        """Note: Temporal references are currently not translated to Julian days.

        Currently, `Earliest existence` and `Latest existence` fields are never defined,
        so this is actually not relevant; if those fields ever were defined, one would
        need to see if existing Julian day converters are able to convert whatever data
        is defined in the table fields.
        """
        begin, end = self.model.earliest_existence, self.model.latest_existence
        if not (begin or end):
            return

        agent = self.model.service
        e92_uri = mkuri(crm.E92_Spacetime_Volume, self.model.place_uri, agent)
        e52_uri = mkuri(crm["E52_Time-Span"], begin, end)
        e13_crm_p160_uri = self.assertion_uri("P160", e92_uri, e52_uri)

        yield from ttl(
            mkuri("P196", self.model.place_uri, e92_uri, agent),
            (RDF.type, star.E13_crm_P196),
            (crm.P140_assigned_attribute_to, self.model.place_uri),
            (crm.P141_assigned, ttl(e92_uri, (RDF.type, crm.E92_Spacetime_Volume))),
            (crm.P14_carried_out_by, agent),
        )

        yield from ttl(
            e13_crm_p160_uri,
            (RDF.type, star.E13_crm_P160),
            (crm.P140_assigned_attribute_to, e92_uri),
            (crm.P141_assigned, ttl(e52_uri, (RDF.type, crm["E52_Time-Span"]))),
        )

        yield (e52_uri, RDFS.label, Literal(f"{begin or ''} - {end or ''}".strip()))

        if begin is not None:
            yield (e52_uri, crm.P82a_begin_of_the_begin, Literal(begin))

        if end is not None:
            yield (e52_uri, crm.P82b_end_of_the_end, Literal(end))

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p160_uri)

    def __iter__(self) -> Iterator[_Triple]:
        return itertools.chain(
            self.base_triples(),
            self.place_id_triples(),
            self.part_of_place_triples(),
            self.place_type_triples(),
            self.place_succession_triples(),
            self.place_population_triples(),
            self.gazetteer_link_triples(),
            self.location_triples(),
            self.temporal_existence_triples(),
        )
