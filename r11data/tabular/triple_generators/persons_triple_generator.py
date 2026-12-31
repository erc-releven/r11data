"""TripleGenerator for the Persons sheet."""

import itertools
from collections.abc import Iterator
from functools import cached_property

from lodkit import ttl
from lodkit.types import Triple as _Triple
from r11data.tabular.models import Person
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.rdf_utils import (
    crm,
    get_source_name_lang_tag,
    lrm,
    mkuri,
    r11_agent,
    r11pros,
    r11spec,
    star,
)
from rdflib import RDF, RDFS, Literal, URIRef


class PersonRDFConverter(_ModelRDFConverter[Person]):
    def base_triples(self) -> Iterator[_Triple]:
        return ttl(
            self.model.person_uri,
            (RDF.type, crm.E21_Person),
            (RDFS.label, Literal(self.model.descriptive_name)),
        )

    def identifier_triples(self) -> Iterator[_Triple]:
        service_uri = URIRef(self.model.service)
        yield (service_uri, RDF.type, lrm.F11_Corporate_Body)

        yield from ttl(
            mkuri(crm.E15_Identifier_Assignment, self.model.identifier, service_uri),
            (RDF.type, crm.E15_Identifier_Assignment),
            (crm.P14_carried_out_by, service_uri),
            (crm.P140_assigned_attribute_to, self.model.person_uri),
            (
                crm.P37_assigned,
                ttl(
                    mkuri(crm.E42_Identifier, self.model.identifier, service_uri),
                    (RDF.type, crm.E42_Identifier),
                    (crm.P190_has_symbolic_content, self.model.identifier),
                    (RDFS.label, self.model.identifier),
                ),
            ),
        )

    def passage_triples(self) -> Iterator[_Triple]:
        if (publication_uri := self.publication_uri) is None:
            return

        yield from ttl(
            publication_uri,
            (RDF.type, r11spec.Publication),
            (RDFS.label, self.publication_label),
        )

        # passage assertions
        passage_uri = self.passage_uri
        assert isinstance(passage_uri, URIRef)

        yield from ttl(
            passage_uri,
            (RDF.type, crm.E33_Linguistic_Object),
            (RDFS.label, self.model.source_text_reference),  # type: ignore ; publication implies text reference
        )
        if (excerpt := self.model.source_text_excerpt) is not None:
            yield (passage_uri, crm.P190_has_symbolic_content, Literal(excerpt))

        # R15 assertions
        e13_lrmoo_r15_uri = mkuri(
            "R15", publication_uri, passage_uri, self.sheets.owner_id, passage_uri
        )
        yield from ttl(
            e13_lrmoo_r15_uri,
            (RDF.type, star.E13_lrmoo_R15),
            (crm.P140_assigned_attribute_to, publication_uri),
            (crm.P141_assigned, passage_uri),
        )

        yield (e13_lrmoo_r15_uri, crm.P14_carried_out_by, self.sheets.owner_id)
        yield from self._p67_triples(e13_lrmoo_r15_uri)

    def appellation_assertion_triples(self) -> Iterator[_Triple]:
        name_orig, name_transl = (
            self.model.name_in_sources_orig,
            self.model.name_in_sources_transl,
        )
        if not (name_orig or name_transl):
            return

        e33_e41_uri = mkuri(crm.E33_E41_Linguistic_Appellation, name_orig, name_transl)
        e13_crm_p1_uri = self.assertion_uri("P1", self.model.person_uri, e33_e41_uri)

        yield from ttl(
            e13_crm_p1_uri,
            (RDF.type, star.E13_crm_P1),
            (crm.P140_assigned_attribute_to, self.model.person_uri),
            (
                crm.P141_assigned,
                ttl(e33_e41_uri, (RDF.type, crm.E33_E41_Linguistic_Appellation)),
            ),
        )

        if name_orig is not None:
            lang = get_source_name_lang_tag(name_orig)
            yield (
                e33_e41_uri,
                crm.P190_has_symbolic_content,
                Literal(name_orig, lang=lang),
            )

        if name_transl is not None:
            yield (
                e33_e41_uri,
                crm.P190_has_symbolic_content,
                Literal(name_transl, lang="en"),
            )

        yield from self.authority_passage_triples(e13_crm_p1_uri)

    @cached_property
    def gender_assignment_uri(self) -> URIRef:
        return mkuri(
            r11spec.Gender_Assignment,
            self.model.person_uri,
            self.authority_uri or r11_agent,
        )

    def gender_appellation_triples(self) -> Iterator[_Triple]:
        if self.model.gender_assignment is None:
            return

        e13_crm_p41_uri = self.assertion_uri(
            "P41", self.gender_assignment_uri, self.model.person_uri
        )

        yield from ttl(
            e13_crm_p41_uri,
            (RDF.type, star.E13_crm_P41),
            (
                crm.P140_assigned_attribute_to,
                ttl(self.gender_assignment_uri, (RDF.type, r11spec.Gender_Assignment)),
            ),
            (crm.P141_assigned, self.model.person_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p41_uri)

    def gender_identifier_triples(self) -> Iterator[_Triple]:
        if (gender := self.model.gender_assignment) is None:
            return

        gender_uri, gender_triples = self._vocabulary_term(r11pros.C11, gender)
        e13_crm_p42_uri = self.assertion_uri(
            "P42", self.gender_assignment_uri, gender_uri
        )

        yield from gender_triples
        yield from ttl(
            e13_crm_p42_uri,
            (RDF.type, star.E13_crm_P42),
            (crm.P140_assigned_attribute_to, self.gender_assignment_uri),
            (crm.P141_assigned, gender_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p42_uri)

    @staticmethod
    def _vocabulary_term(
        term_class: URIRef, label: str
    ) -> tuple[URIRef, Iterator[_Triple]]:
        """Return the URI and the triples of a controlled vocabulary term."""
        uri = mkuri(term_class, label)
        return uri, ttl(
            uri, (RDF.type, term_class), (RDFS.label, Literal(label, lang="en"))
        )

    def _embodiment_uri(self, embodiment_class: URIRef, term_uri: URIRef) -> URIRef:
        """Mint the URI of the node that ties a person to a vocabulary term.

        These nodes (C1, C13, C21, C23) are temporally scoped, and sources may
        disagree on the time frame. Each passage therefore gets its own node, in
        the same way that each factoid does in the PBW import. A row without a
        passage falls back to the authority.
        """
        return mkuri(
            embodiment_class,
            self.model.person_uri,
            term_uri,
            self.passage_uri or self.authority_uri,
        )

    def ethnic_group_triples(self) -> Iterator[_Triple]:
        if (ethnicity := self.model.ethnicity) is None:
            return

        ethnic_group_uri, ethnic_group_triples = self._vocabulary_term(
            r11spec.Ethnic_Group, ethnicity
        )
        e13_crm_p107_uri = self.assertion_uri(
            "P107", ethnic_group_uri, self.model.person_uri
        )

        yield from ethnic_group_triples
        yield from ttl(
            e13_crm_p107_uri,
            (RDF.type, star.E13_crm_P107),
            (crm.P140_assigned_attribute_to, ethnic_group_uri),
            (crm.P141_assigned, self.model.person_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_crm_p107_uri)

    def social_role_triples(self) -> Iterator[_Triple]:
        if (social_role := self.model.social_role) is None:
            return

        social_role_uri, social_role_triples = self._vocabulary_term(
            r11pros.C2, social_role
        )
        social_role_embodiment_uri = self._embodiment_uri(r11pros.C1, social_role_uri)

        yield from social_role_triples

        # P13 triples
        e13_sdhss_p13_uri = self.assertion_uri(
            "SP13", social_role_embodiment_uri, self.model.person_uri
        )

        yield from ttl(
            e13_sdhss_p13_uri,
            (RDF.type, star.E13_sdhss_P13),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    social_role_embodiment_uri,
                    (RDF.type, r11pros.C1),
                    (RDFS.label, social_role),
                ),
            ),
            (crm.P141_assigned, self.model.person_uri),
        )

        # P14 triples
        e13_sdhss_p14_uri = self.assertion_uri(
            "SP14", social_role_embodiment_uri, social_role_uri
        )

        yield from ttl(
            e13_sdhss_p14_uri,
            (RDF.type, star.E13_sdhss_P14),
            (crm.P140_assigned_attribute_to, social_role_embodiment_uri),
            (crm.P141_assigned, social_role_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_sdhss_p13_uri)
        yield from self.authority_passage_triples(e13_sdhss_p14_uri)

    def legal_role_triples(self) -> Iterator[_Triple]:
        if (legal_role := self.model.legal_role) is None:
            return

        legal_role_uri, legal_role_triples = self._vocabulary_term(
            r11pros.C12, legal_role
        )
        legal_role_embodiment_uri = self._embodiment_uri(r11pros.C13, legal_role_uri)

        yield from legal_role_triples

        # P26 triples
        e13_sdhss_p26_uri = self.assertion_uri(
            "SP26", legal_role_embodiment_uri, self.model.person_uri
        )

        yield from ttl(
            e13_sdhss_p26_uri,
            (RDF.type, star.E13_sdhss_P26),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    legal_role_embodiment_uri,
                    (RDF.type, r11pros.C13),
                    (RDFS.label, legal_role),
                ),
            ),
            (crm.P141_assigned, self.model.person_uri),
        )

        # P33 triples
        e13_sdhss_p33_uri = self.assertion_uri(
            "SP33", legal_role_embodiment_uri, legal_role_uri
        )

        yield from ttl(
            e13_sdhss_p33_uri,
            (RDF.type, star.E13_sdhss_P33),
            (crm.P140_assigned_attribute_to, legal_role_embodiment_uri),
            (crm.P141_assigned, legal_role_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_sdhss_p26_uri)
        yield from self.authority_passage_triples(e13_sdhss_p33_uri)

    def language_skill_triples(self) -> Iterator[_Triple]:
        if (language_skill := self.model.language_skill) is None:
            return

        language_skill_uri, language_skill_triples = self._vocabulary_term(
            r11pros.C29, language_skill
        )
        language_skill_embodiment_uri = self._embodiment_uri(
            r11pros.C21, language_skill_uri
        )

        yield from language_skill_triples

        # P38 triples
        e13_sdhss_p38_uri = self.assertion_uri(
            "SP38", self.model.person_uri, language_skill_embodiment_uri
        )

        yield from ttl(
            e13_sdhss_p38_uri,
            (RDF.type, star.E13_sdhss_P38),
            (crm.P140_assigned_attribute_to, self.model.person_uri),
            (
                crm.P141_assigned,
                ttl(
                    language_skill_embodiment_uri,
                    (RDF.type, r11pros.C21),
                    (RDFS.label, language_skill),
                ),
            ),
        )

        # P37 triples
        e13_sdhss_p37_uri = self.assertion_uri(
            "SP37", language_skill_embodiment_uri, language_skill_uri
        )

        yield from ttl(
            e13_sdhss_p37_uri,
            (RDF.type, star.E13_sdhss_P37),
            (crm.P140_assigned_attribute_to, language_skill_embodiment_uri),
            (crm.P141_assigned, language_skill_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_sdhss_p38_uri)
        yield from self.authority_passage_triples(e13_sdhss_p37_uri)

    def religion_triples(self) -> Iterator[_Triple]:
        if (religion := self.model.religion) is None:
            return

        religion_uri, religion_triples = self._vocabulary_term(r11pros.C24, religion)
        religion_embodiment_uri = self._embodiment_uri(r11pros.C23, religion_uri)

        yield from religion_triples

        # P36 triples
        e13_sdhss_p36_uri = self.assertion_uri(
            "SP36", religion_embodiment_uri, self.model.person_uri
        )

        yield from ttl(
            e13_sdhss_p36_uri,
            (RDF.type, star.E13_sdhss_P36),
            (
                crm.P140_assigned_attribute_to,
                ttl(
                    religion_embodiment_uri,
                    (RDF.type, r11pros.C23),
                    (RDFS.label, religion),
                ),
            ),
            (crm.P141_assigned, self.model.person_uri),
        )

        # P35 triples
        e13_sdhss_p35_uri = self.assertion_uri(
            "SP35", religion_embodiment_uri, religion_uri
        )

        yield from ttl(
            e13_sdhss_p35_uri,
            (RDF.type, star.E13_sdhss_P35),
            (crm.P140_assigned_attribute_to, religion_embodiment_uri),
            (crm.P141_assigned, religion_uri),
        )

        # authority + passage triples
        yield from self.authority_passage_triples(e13_sdhss_p36_uri)
        yield from self.authority_passage_triples(e13_sdhss_p35_uri)

    def __iter__(self) -> Iterator[_Triple]:
        return itertools.chain(
            self.base_triples(),
            self.identifier_triples(),
            self.passage_triples(),
            self.appellation_assertion_triples(),
            self.gender_appellation_triples(),
            self.gender_identifier_triples(),
            self.ethnic_group_triples(),
            self.social_role_triples(),
            self.legal_role_triples(),
            self.language_skill_triples(),
            self.religion_triples(),
        )
