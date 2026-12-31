"""TripleGenerator for the text expressions in the Text publications sheet."""

import itertools
from collections.abc import Iterator
from functools import cached_property

from lodkit import ttl
from lodkit.types import Triple as _Triple
from r11data.tabular.models import TextPublication
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.date_parser import generate_date_triples
from r11data.tabular.utils.rdf_utils import (
    crm,
    lrm,
    mkuri,
    r11spec,
    star,
)
from rdflib import RDF, RDFS, URIRef


class TextPublicationsRDFConverter(_ModelRDFConverter[TextPublication]):
    """RDFConverter for the text expressions in the 'Text publications' sheet.

    Their publications are handled by the EditionsRDFConverter.
    """

    @cached_property
    def author_uri(self) -> URIRef | None:
        return self.agent_uri(self.model.author, self.model.author_group)

    @cached_property
    def text_expression_creation_uri(self) -> URIRef:
        return mkuri(
            lrm.F28_Expression_Creation, self.model.text_identifier, self.author_uri
        )

    def base_triples(self) -> Iterator[_Triple]:
        yield from ttl(
            self.model.text_expression_uri,
            (RDF.type, r11spec.Text_Expression),
            (RDFS.label, self.model.text_identifier),
        )

        e13_lrmoo_r17_uri = self.assertion_uri(
            "R17", self.text_expression_creation_uri, self.model.text_expression_uri
        )

        yield from ttl(
            e13_lrmoo_r17_uri,
            (RDF.type, star.E13_lrmoo_R17),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    self.text_expression_creation_uri,
                    (RDF.type, lrm.F28_Expression_Creation),
                ),
            ),
            (crm.P141_assigned, self.model.text_expression_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_lrmoo_r17_uri)

    def title_assertion_triples(self) -> Iterator[_Triple]:
        if (text_name := self.model.text_name) is None:
            return

        appellation_uri = mkuri(crm.E33_E41_Linguistic_Appellation, text_name)
        e13_crm_p1_uri = self.assertion_uri(
            "P1", self.model.text_expression_uri, appellation_uri
        )

        yield from ttl(
            e13_crm_p1_uri,
            (RDF.type, star.E13_crm_P1),
            (crm.P140_assigned_attribute_to, self.model.text_expression_uri),
            (
                crm.P141_assigned,
                ttl(
                    appellation_uri,
                    (RDF.type, crm.E33_E41_Linguistic_Appellation),
                    (crm.P190_has_symbolic_content, text_name),
                ),
            ),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p1_uri)

    def creation_time_assertion_triples(self) -> Iterator[_Triple]:
        if (creation_date := self.model.creation_date) is None:
            return

        e52_uri = mkuri(crm["E52_Time-Span"], creation_date)
        e13_crm_p4_uri = self.assertion_uri(
            "P4", self.text_expression_creation_uri, e52_uri
        )

        yield from ttl(
            e13_crm_p4_uri,
            (RDF.type, star.E13_crm_P4),
            (crm.P140_assigned_attribute_to, self.text_expression_creation_uri),
            (crm.P141_assigned, ttl(e52_uri, (RDF.type, crm["E52_Time-Span"]))),
        )

        yield from generate_date_triples(e52_uri, creation_date)
        yield from self.authority_passage_triples(e13_crm_p4_uri)

    def creation_author_assertion_triples(self) -> Iterator[_Triple]:
        if self.author_uri is None:
            return

        e13_crm_p14_uri = self.assertion_uri(
            "P14", self.text_expression_creation_uri, self.author_uri
        )

        yield from ttl(
            e13_crm_p14_uri,
            (RDF.type, star.E13_crm_P14),
            (crm.P140_assigned_attribute_to, self.text_expression_creation_uri),
            (crm.P141_assigned, self.author_uri),
        )
        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p14_uri)

    def __iter__(self) -> Iterator[_Triple]:
        return itertools.chain(
            self.base_triples(),
            self.title_assertion_triples(),
            self.creation_time_assertion_triples(),
            self.creation_author_assertion_triples(),
        )
