"""TripleGenerator for the Boulloteria sheet."""

import itertools
from collections.abc import Iterator

from lodkit import ttl
from lodkit.types import Triple as _Triple
from r11data.tabular.models import Boulloteria, LeadSeals
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.date_parser import generate_date_triples
from r11data.tabular.utils.rdf_utils import crm, mkuri, r11_agent, r11spec, so, star
from rdflib import RDF, RDFS, URIRef


class BoulloteriaRDFConverter(_ModelRDFConverter[Boulloteria]):
    def base_triples(self) -> Iterator[_Triple]:
        yield from ttl(
            self.model.boulloterion_uri,
            (RDF.type, r11spec.Boulloterion),
            (RDFS.label, self.model.boulloterion_title),
        )

        if (external_url := self.model.external_url) is not None:
            yield (
                URIRef(str(external_url)),
                so.ID7_matches,
                self.model.boulloterion_uri,
            )

    def id_assertion_triples(self) -> Iterator[_Triple]:
        agent = self.authority_uri or r11_agent
        title = self.model.boulloterion_title
        e15_uri = mkuri(crm.E15_Identifier_Assignment, title, agent)

        yield from ttl(
            e15_uri,
            (RDF.type, crm.E15_Identifier_Assignment),
            (crm.P140_assigned_attribute_to, self.model.boulloterion_uri),
            (
                crm.P37_assigned,
                ttl(
                    mkuri(crm.E42_Identifier, title, agent),
                    (RDF.type, crm.E42_Identifier),
                    (
                        crm.P190_has_symbolic_content,
                        f"{self.model.boulloterion_title} (Boulloterion ID)",
                    ),
                ),
            ),
        )

        yield from self.authority_passage_triples(e15_uri)

    def production_assertion_triples(self) -> Iterator[_Triple]:
        e13_crm_p108_uri = self.assertion_uri(
            "P108", self.model.boulloterion_uri, self.model.boulloterion_production_uri
        )

        yield from ttl(
            e13_crm_p108_uri,
            (RDF.type, star.E13_crm_P108),
            (crm.P140_assigned_attribute_to, self.model.boulloterion_uri),
            (crm.P141_assigned, self.model.boulloterion_production_uri),
        )

        yield from self.authority_passage_triples(e13_crm_p108_uri)

    def production_time_span_assertion_triples(self) -> Iterator[_Triple]:
        e52_uri = mkuri(crm["E52_Time-Span"], self.model.dating)
        e13_crm_p4_uri = self.assertion_uri(
            "P4", self.model.boulloterion_production_uri, e52_uri
        )

        yield from ttl(
            e13_crm_p4_uri,
            (RDF.type, star.E13_crm_P4),
            (crm.P140_assigned_attribute_to, self.model.boulloterion_production_uri),
            (crm.P141_assigned, ttl(e52_uri, (RDF.type, crm["E52_Time-Span"]))),
        )

        yield from generate_date_triples(e52_uri, self.model.dating)
        yield from self.authority_passage_triples(e13_crm_p4_uri)

    def produced_seal_triples(self) -> Iterator[_Triple]:
        seal_model: LeadSeals | None = self.lookup(
            self.sheets.lead_seals,
            LeadSeals,
            "Boulloterion",
            self.model.boulloterion_title,
            strict=False,
        )

        if seal_model is None:
            return

        e13_spec_l1_uri = self.assertion_uri(
            "L1", self.model.boulloterion_uri, seal_model.seal_uri
        )

        yield from ttl(
            e13_spec_l1_uri,
            (RDF.type, star.E13_spec_L1),
            (crm.P140_assigned_attribute_to, self.model.boulloterion_uri),
            (crm.P141_assigned, seal_model.seal_uri),
        )

        yield from self.authority_passage_triples(e13_spec_l1_uri)

    def ownership_triples(self) -> Iterator[_Triple]:
        owner = self.model.owner
        owner_uri = self.get_person_data(person_id=owner).person_uri if owner else None
        ownership_uri = mkuri(
            crm.E8_Acquisition, self.model.boulloterion_uri, owner_uri
        )
        e52_uri = mkuri(crm["E52_Time-Span"], self.model.dating)
        e13_crm_p24_uri = self.assertion_uri(
            "P24", ownership_uri, self.model.boulloterion_uri
        )
        e13_crm_p4_uri = self.assertion_uri("P4", ownership_uri, e52_uri)

        # ownership: base
        yield from ttl(
            e13_crm_p24_uri,
            (RDF.type, star.E13_crm_P24),
            (
                crm.P140_assigned_attribute_to,
                ttl(ownership_uri, (RDF.type, crm.E8_Acquisition)),
            ),
            (crm.P141_assigned, self.model.boulloterion_uri),
        )

        # ownership: timeframe
        yield from ttl(
            e13_crm_p4_uri,
            (RDF.type, star.E13_crm_P4),
            (crm.P140_assigned_attribute_to, ownership_uri),
            (
                crm.P141_assigned,
                ttl(
                    e52_uri,
                    (RDF.type, crm["E52_Time-Span"]),
                ),
            ),
        )

        yield from generate_date_triples(e52_uri, self.model.dating)

        # authority/passage triples
        yield from self.authority_passage_triples(e13_crm_p24_uri)
        yield from self.authority_passage_triples(e13_crm_p4_uri)

        # ownership: owner
        if owner_uri is None:
            return

        e13_crm_p22 = self.assertion_uri("P22", ownership_uri, owner_uri)

        yield from ttl(
            e13_crm_p22,
            (RDF.type, star.E13_crm_P22),
            (crm.P140_assigned_attribute_to, ownership_uri),
            (crm.P141_assigned, owner_uri),
        )

        yield from self.authority_passage_triples(e13_crm_p22)

    def __iter__(self) -> Iterator[_Triple]:
        return itertools.chain(
            self.base_triples(),
            self.id_assertion_triples(),
            self.produced_seal_triples(),
            self.ownership_triples(),
        )
