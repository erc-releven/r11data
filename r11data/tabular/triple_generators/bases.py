"""Base classes for triple generators."""

from collections.abc import Iterable, Iterator
from functools import cached_property
from typing import Literal as TLiteral
from typing import overload

import pandas as pd
import structlog
from lodkit.types import Triple as _Triple
from pydantic import BaseModel
from r11data.tabular.models import Person
from r11data.tabular.utils.df_utils import Sheets
from r11data.tabular.utils.lookups import author_group_titles
from r11data.tabular.utils.rdf_utils import (
    RelevenGraph,
    crm,
    mkuri,
    r11_agent,
    r11spec,
)
from rdflib import Graph, URIRef

logger = structlog.get_logger()


class _ModelRDFConverter[_TModel: BaseModel](Iterable[_Triple]):
    def __init__(self, model: _TModel, sheets: Sheets):
        self.model = model
        self.sheets = sheets

    @cached_property
    def publication_label(self) -> str | None:
        """The edition cited in the row's 'Source text/publication' field.

        The field normally holds a text identifier. If it isn't one, rows of the
        'Text publications' sheet fall back on their own edition; elsewhere, the
        value itself identifies the publication.
        """
        publication = getattr(self.model, "source_text_publication", None)
        own_edition = getattr(self.model, "edition", None)
        return self.edition_of(publication) or own_edition or publication

    def edition_of(self, text_identifier: str | None) -> str | None:
        """Look up the edition of a text in the editions sheet."""
        df = self.sheets.editions
        editions = df.loc[df["Text identifier"] == text_identifier, "Edition"]
        return None if editions.empty else editions.iloc[0]

    @cached_property
    def publication_uri(self) -> URIRef | None:
        if self.publication_label is None:
            return None
        return self.publication_uri_for(self.publication_label)

    @staticmethod
    def publication_uri_for(edition: str) -> URIRef:
        return mkuri(r11spec.Publication, edition, r11_agent)

    @cached_property
    def passage_uri(self) -> URIRef | None:
        """Passage / Linguistic Object URI; this is the source of a row's assertions."""
        if self.publication_uri is None:
            return None
        return mkuri(
            self.publication_uri,
            self.model.source_text_reference,  # type: ignore
            self.model.source_text_excerpt,  # type: ignore
        )

    @cached_property
    def authority_uri(self) -> URIRef | None:
        """The person or author group responsible for a row's assertions."""
        return self.agent_uri(
            person_id=getattr(self.model, "authority", None),
            group_id=getattr(self.model, "authority_group", None),
        )

    def agent_uri(self, person_id: str | None, group_id: str | None) -> URIRef | None:
        """Look up the URI of a person or, failing that, of an author group."""
        if person_id:
            person = self.get_person_data(person_id=person_id, strict=False)
            return person.person_uri if person else None
        if group_id:
            return self.author_group_uri(group_id)
        return None

    def author_group_uri(self, group_identifier: str) -> URIRef | None:
        title = author_group_titles(self.sheets).get(group_identifier)
        if title is None:
            logger.warn(f"Lookup for author group '{group_identifier}' failed.")
            return None
        return mkuri(r11spec.Author_Group, title, r11_agent)

    def assertion_uri(self, key: str, subject: URIRef, obj: URIRef) -> URIRef:
        """Mint the URI of an assertion that has the row's authority and source.

        `key` is the short property key used in the PBW import, e.g. "P1" or "SP13".
        Use this together with `authority_passage_triples`.
        """
        return mkuri(key, subject, obj, self.authority_uri, self.passage_uri)

    @overload
    def lookup[_TLookupModel: BaseModel](
        self,
        sheet: pd.DataFrame,
        model: type[_TLookupModel],
        column: str,
        key: str,
        strict: TLiteral[False],
    ) -> _TLookupModel | None: ...
    @overload
    def lookup[_TLookupModel: BaseModel](
        self,
        sheet: pd.DataFrame,
        model: type[_TLookupModel],
        column: str,
        key: str,
        strict: TLiteral[True],
    ) -> _TLookupModel: ...

    def lookup[_TLookupModel: BaseModel](
        self,
        sheet: pd.DataFrame,
        model: type[_TLookupModel],
        column: str,
        key: str,
        strict: bool = True,
    ) -> _TLookupModel | None:
        """Primitive relational lookup abstraction."""
        mask = sheet[column] == key
        _row = sheet[mask]

        if _row.empty:
            msg = f"Relational lookup for '{column}' with value '{key}' failed."
            logger.warn(msg)
            if strict:
                raise RuntimeError(msg)
            return None

        row = _row.iloc[0]
        return model(**row.to_dict())

    @overload
    def get_person_data(
        self, person_id: str, strict: TLiteral[True] = True
    ) -> Person: ...
    @overload
    def get_person_data(
        self, person_id: str, strict: TLiteral[False]
    ) -> Person | None: ...
    def get_person_data(self, person_id: str, strict: bool = True) -> Person | None:
        """Relational Persons lookup.

        Perform a lookup in the Persons sheet for the 'ID string' field
        and return a Person model instance from the first matching row.
        """
        persons_df: pd.DataFrame = self.sheets.persons
        mask = persons_df["ID string"].str.lower() == person_id.lower()
        _row = persons_df[mask]

        if _row.empty:
            msg = f"Relational lookup for Person ID '{person_id}' failed."
            logger.warn(msg)
            if strict:
                raise RuntimeError(msg)
            return None

        row = _row.iloc[0]
        return Person(**row.to_dict())

    def _p14_triples(self, e13_uri: URIRef) -> Iterator[_Triple]:
        """Assert P14 about an E13 and the row's authority."""
        if self.authority_uri is not None:
            yield (e13_uri, crm.P14_carried_out_by, self.authority_uri)

    def _p67_triples(self, e13_uri: URIRef) -> Iterator[_Triple]:
        """Assert P67 about the row's passage and an E13."""
        if self.passage_uri is not None:
            yield (self.passage_uri, crm.P67_refers_to, e13_uri)

    def authority_passage_triples(self, e13_uri: URIRef) -> Iterator[_Triple]:
        """Triple generator for yielding authority and passage triples."""
        yield from self._p14_triples(e13_uri=e13_uri)
        yield from self._p67_triples(e13_uri=e13_uri)


class TripleGenerator[_TModel: BaseModel](Iterable[_Triple]):
    def __init__(
        self,
        focus_sheet: pd.DataFrame,
        sheets: Sheets,
        model_type: type[_TModel],
        model_converter: type[_ModelRDFConverter],
    ) -> None:
        self.focus_sheet = focus_sheet
        self.sheets = sheets
        self.model_type = model_type
        self.model_converter = model_converter

    def __iter__(self) -> Iterator[_Triple]:
        for _, row_series in self.focus_sheet.iterrows():
            model_instance: _TModel = self.model_type(**row_series.to_dict())
            yield from self.model_converter(model=model_instance, sheets=self.sheets)

    @overload
    def to_graph(self, graph: None = None) -> RelevenGraph: ...

    @overload
    def to_graph[TGraph: Graph](self, graph: TGraph) -> TGraph: ...

    def to_graph(self, graph: Graph | None = None) -> Graph:
        _graph: Graph = RelevenGraph() if graph is None else graph

        for triple in self:
            _graph.add(triple)

        return _graph
