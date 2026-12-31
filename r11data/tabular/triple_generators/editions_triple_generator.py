"""TripleGenerator for the publications in the Text publications sheet."""

import itertools
from collections.abc import Iterator
from functools import cached_property

from lodkit import ttl
from lodkit.types import Triple as _Triple
from r11data.tabular.models import Edition
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.rdf_utils import (
    crm,
    lrm,
    mkuri,
    r11spec,
    star,
)
from rdflib import RDF, RDFS, URIRef


class EditionsRDFConverter(_ModelRDFConverter[Edition]):
    """RDFConverter for the publications in the 'Text publications' sheet.

    The texts themselves are handled by the TextPublicationsRDFConverter.
    """

    @cached_property
    def text_publication_uri(self) -> URIRef:
        return self.publication_uri_for(self.model.edition)

    @cached_property
    def editor_uri(self) -> URIRef | None:
        return self.agent_uri(self.model.editor, self.model.editor_group)

    @cached_property
    def text_publication_creation_uri(self) -> URIRef:
        return mkuri(lrm.F28_Expression_Creation, self.model.edition, self.editor_uri)

    def edition_base_triples(self) -> Iterator[_Triple]:
        return ttl(
            self.text_publication_uri,
            (RDF.type, r11spec.Publication),
            (RDFS.label, self.model.edition),
        )

    def edition_creation_assertion_triples(self) -> Iterator[_Triple]:
        e13_lrmoo_r17_uri = self.assertion_uri(
            "R17", self.text_publication_creation_uri, self.text_publication_uri
        )

        yield from ttl(
            e13_lrmoo_r17_uri,
            (RDF.type, star.E13_lrmoo_R17),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    self.text_publication_creation_uri,
                    (RDF.type, lrm.F28_Expression_Creation),
                ),
            ),
            (crm.P141_assigned, self.text_publication_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_lrmoo_r17_uri)

    def edition_editor_assertion_triples(self) -> Iterator[_Triple]:
        if self.editor_uri is None:
            return

        e13_crm_p14_uri = self.assertion_uri(
            "P14", self.text_publication_creation_uri, self.editor_uri
        )

        yield from ttl(
            e13_crm_p14_uri,
            (RDF.type, star.E13_crm_P14),
            (crm.P140_assigned_attribute_to, self.text_publication_creation_uri),
            (crm.P141_assigned, self.editor_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p14_uri)

    def edition_of_text_assertion_triples(self) -> Iterator[_Triple]:
        e13_lrmoo_r76_uri = self.assertion_uri(
            "R76", self.text_publication_uri, self.model.text_expression_uri
        )

        yield from ttl(
            e13_lrmoo_r76_uri,
            (RDF.type, star.E13_lrmoo_R76),
            (crm.P140_assigned_attribute_to, self.text_publication_uri),
            (crm.P141_assigned, self.model.text_expression_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_lrmoo_r76_uri)

    def __iter__(self) -> Iterator[_Triple]:
        # Rows without a source only serve to look up the edition of a cited text.
        if self.model.source_text_publication is None:
            return iter(())

        return itertools.chain(
            self.edition_base_triples(),
            self.edition_creation_assertion_triples(),
            self.edition_editor_assertion_triples(),
            self.edition_of_text_assertion_triples(),
        )
