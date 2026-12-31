import itertools
import logging
import warnings
from collections.abc import Iterable
from hashlib import sha256
from pathlib import PurePath
from types import MappingProxyType
from typing import IO, Self, TextIO
from typing import Literal as TypingLiteral
from uuid import uuid4

from lodkit.types import Triple
from r11data.utils.paths import ontologies_path
from r11data.utils.text import nfc
from rdflib import Graph, Namespace, URIRef
from rdflib.parser import InputSource
from rdflib.query import Result

logger = logging.getLogger(__name__)


type GraphParseSource = IO[bytes] | TextIO | InputSource | str | bytes | PurePath
"""Source parameter type for rdflib.Graph.parse."""


class NoSolutionException(Exception): ...


class EmptySolutionException(Exception): ...  # pragma: no cover


class ClosedOntologyNamespace:
    """Ontology-based Namespace constructor.

    ClosedOntologyNamespace allows constructing a namespace
    based on an Ontology or generally an RDF graph source.

    Given a lodkit.types.GraphParseSource or an rdflib.Graph,
    the source is queried for RDF class and property definition assertions.
    RDF term names are extracted by splitting the last IRI segment delimited by
    '#', '/' or ':' and  matching name/IRI pairs are registered in the namespace mapping.

    Namespace members are accessible as both attributes and items of a given
    `ClosedOntologyNamespace` instance, i.e. attribute and item access is routed
    to `ClosedOntologyNamespace.mapping`. For dictionary operations over the namespace mapping,
    the public `ClosedOntologyNamespace.mapping` can be accessed directly.

    In the case of RDF term names conflicting with class namespace names,
    the class namespace names take precedence for attribute access;
    conflicting RDF terms are still accessible via item lookup
    or through the `ClosedOntologyNamespace.mapping` proxy.

    """

    _query = """
    prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    prefix owl: <http://www.w3.org/2002/07/owl#>

    select distinct ?name ?uri
    where {
    values ?type {
      rdfs:Class
      owl:Class

      rdfs:Datatype 

      rdf:Property
      owl:ObjectProperty
      owl:DatatypeProperty
      owl:AnnotationProperty

      owl:NamedIndividual
    }

    ?uri a ?type .
    filter (isIRI(?uri))

    bind (replace(str(?uri), "^.*[#/:]", "") AS ?name)
    filter (?name != "")
    }
    """

    def __init__(self, source: GraphParseSource | Graph, *parse_args, **parse_kwargs):
        self.source = source

        graph: Graph = (
            self.source
            if isinstance(self.source, Graph)
            else Graph().parse(source=self.source, *parse_args, **parse_kwargs)
        )
        sparql_result: Result = graph.query(self._query)

        self.mapping: MappingProxyType[str, URIRef] = self._get_uris(
            sparql_result=sparql_result
        )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<{self.__class__.__name__} source={self.source!r}>"

    def __getattr__(self, value):
        return self[value]

    def __getitem__(self, key: str) -> URIRef:
        try:
            return self.mapping[key]
        except KeyError:
            raise AttributeError(
                f"'{self.__class__.__name__}' object has no attribute '{key}'."
            )

    def _get_uris(self, sparql_result: Result) -> MappingProxyType[str, URIRef]:
        _bindings = sparql_result.bindings

        match _bindings:
            case []:
                raise NoSolutionException()
            case [{**items}] if not items:  # pragma: no cover (unreachable)
                raise EmptySolutionException()
            case _:
                return MappingProxyType(
                    {
                        str(binding["name"]): binding["uri"]  # type: ignore
                        for binding in _bindings
                    }
                )


crm = ClosedOntologyNamespace(source=ontologies_path / "crm.ttl")
crmdig = ClosedOntologyNamespace(source=ontologies_path / "crmdig.ttl")
lrm = ClosedOntologyNamespace(source=ontologies_path / "lrmoo.ttl")

star = ClosedOntologyNamespace(source=ontologies_path / "star.ttl")
r11spec = ClosedOntologyNamespace(source=ontologies_path / "r11spec.ttl")
r11pros = ClosedOntologyNamespace(source=ontologies_path / "r11pros.ttl")
pwro = ClosedOntologyNamespace(source=ontologies_path / "pwro.ttl")

aaao = ClosedOntologyNamespace(source=ontologies_path / "aaao.ttl")
so = ClosedOntologyNamespace(source=ontologies_path / "so.ttl")

r11 = Namespace("https://r11.eu/rdf/resource/")


class URIConstructorFactory:
    """URI constructor implementing the RELEVEN URI minting policy.
    Hash values are stringified, NFC-normalised, stripped and lowercased, then
    joined with " / ". None values are optional components without a value
    (e.g. an assertion without a source) and are left out of the hash.
    """

    def __init__(
        self,
        namespace: str,
    ) -> None:
        self.namespace = Namespace(namespace)

    def __call__(self, *hash_values: str | None) -> URIRef:
        if not hash_values:
            segment = str(uuid4())
            return self.namespace[segment]

        _hash_values: list[str] = [
            nfc(x).strip().lower() for x in hash_values if x is not None
        ]
        if not _hash_values:
            raise ValueError("Cannot mint a URI from None values only.")

        hash_value: bytes = " / ".join(_hash_values).encode("utf8")

        digest = sha256(hash_value).hexdigest()
        segment = digest[:36]

        return self.namespace[segment]


mkuri = URIConstructorFactory(r11)

r11_agent = URIRef("https://r11.eu/")
orcid_agent = URIRef("https://orcid.org/")
viaf_agent = URIRef("https://viaf.org/")

tara_uri = mkuri("316505144", viaf_agent)
lewis_uri = mkuri("0009-0007-3535-6823", orcid_agent)
aleks_uri = mkuri("0009-0007-1432-0127", orcid_agent)
marton_uri = mkuri("0009-0003-2128-2158", orcid_agent)
kati_uri = mkuri("5763168740919379530008", viaf_agent)


class RelevenGraph(Graph): ...


def get_source_name_lang_tag(
    source_name: str,
) -> TypingLiteral["xcl", "grc", "ar"] | None:
    code = ord(source_name[0])

    match code:
        case c if 0x0530 <= c <= 0x058F:
            return "xcl"
        case c if 0x0370 <= c <= 0x03FF or 0x1F00 <= c <= 0x1FFF:
            return "grc"
        case c if (
            0x0600 <= c <= 0x06FF or 0x0750 <= c <= 0x077F or 0x08A0 <= c <= 0x08FF
        ):
            return "ar"
        case _:
            return None


class TripleChain(itertools.chain[Triple]):
    """A simple itertools.chain for chaining lodkit.types.Triple iterables.

    TripleChain implements a fluid chain interface,
    i.e TripleChain objects can be chained repeatedly.

    TripleChain also exposes a to_graph method that generates a Graph
    from the triples stored in the TripleChain.
    Note that calling to_graph exhausts the TripleChain object.
    """

    def chain(self, *others: Iterable[Triple]) -> Self:
        return self.__class__(self, *others)

    def to_graph(self: Iterable[Triple], graph: Graph | None = None) -> Graph:
        _graph: Graph = Graph() if graph is None else graph

        for triple in self:
            _graph.add(triple)

        if not _graph:
            msg = f"Graph object '{_graph}' is empty. This might indicate an exhausted iterator."
            warnings.warn(msg)

        return _graph
