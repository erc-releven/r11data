"""TripleGenerator for the Author groups sheet."""

import itertools
from collections.abc import Iterator

from lodkit import ttl
from lodkit.types import Triple as _Triple
from r11data.tabular.models import AuthorGroup, Person
from r11data.tabular.triple_generators.bases import _ModelRDFConverter
from r11data.tabular.utils.lookups import author_group_titles
from r11data.tabular.utils.rdf_utils import crm, r11spec
from rdflib import RDF, RDFS


class AuthorGroupsRDFConverter(_ModelRDFConverter[AuthorGroup]):
    def base_triples(self) -> Iterator[_Triple]:
        group_uri = self.author_group_uri(self.model.group_identifier)
        assert group_uri is not None

        yield from ttl(
            group_uri,
            (RDF.type, r11spec.Author_Group),
            (
                RDFS.label,
                author_group_titles(self.sheets)[self.model.group_identifier],
            ),
        )

        group_member_model: Person | None = self.get_person_data(
            self.model.group_member, strict=False
        )

        if group_member_model is not None:
            yield (
                group_uri,
                crm.P107_has_current_or_former_member,
                group_member_model.person_uri,
            )

    def __iter__(self) -> Iterator[_Triple]:
        return itertools.chain(self.base_triples())
