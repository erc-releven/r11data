from collections.abc import Iterator
import itertools
import json

from lodkit import NamespaceGraph, _Triple, ttl
from r11data.tabular.utils.rdf_utils import mkuri, r11spec, star
from r11data.utils.paths import data_kekaumenos, output
from r11data.utils.text import nfc
from rdflib import Graph, Namespace, RDF, RDFS, URIRef

crm = Namespace("http://www.cidoc-crm.org/cidoc-crm/")

# Identify Aleks
ORCID_SERVICE = "https://orcid.org/"
ORCID_ALEKS = "0009-0007-1432-0127"
aleks_uri = mkuri(ORCID_ALEKS, ORCID_SERVICE)
aleks_orcid_uri = mkuri(crm.E42_Identifier, ORCID_ALEKS, ORCID_SERVICE)


class KekaumenosGraph(NamespaceGraph):
    crm = Namespace("http://www.cidoc-crm.org/cidoc-crm/")
    star = Namespace("https://r11.eu/ns/star/")


def aleks_triples() -> Iterator[_Triple]:
    return ttl(
        aleks_uri,
        (RDF.type, crm.E21_Person),
        (RDFS.label, "Anđelović, Aleksandar"),
        (
            crm.P1_is_identified_by,
            ttl(
                aleks_orcid_uri,
                (RDF.type, crm.E42_Identifier),
                (crm.P190_has_symbolic_content, ORCID_ALEKS),
            ),
        ),
    )


def passage_uri(data: dict) -> URIRef:
    kekaumenos_edition = (
        "Raccomandazioni e consigli di un galantuomo (Strategikon). "
        "Testo critico, traduzione e note, Hellenica 2. "
        "Testi e strumenti di letteratura greca antica, medievale e umanistica, "
        "Alessandria 1998"
    )
    publication_uri = mkuri(
        r11spec.Publication, nfc(kekaumenos_edition), "https://r11.eu/"
    )
    return mkuri(publication_uri, nfc(data["r11_label"]), nfc(data["r11_text"]))


def generate_relation_triples(data: dict) -> Iterator[_Triple]:
    passage = passage_uri(data)
    saws_passage = URIRef(data["saws_uri"])

    return ttl(
        # use URI policy for assertions: property / subject / object / authority
        mkuri("ID5", passage, saws_passage, aleks_uri),
        (RDF.type, star.E13_so_ID5),
        (crm.P14_carried_out_by, aleks_uri),
        (crm.P140_assigned_attribute_to, passage),
        (crm.P141_assigned, saws_passage),
    )


def generate_kekaumenos_graph() -> Graph:
    with open(data_kekaumenos / "final" / "matches_selected_items.json") as f:  # type: ignore
        json_data = json.load(f)

        triples = itertools.chain(
            *map(generate_relation_triples, json_data), aleks_triples()
        )

        graph = KekaumenosGraph()

        for triple in triples:
            graph.add(triple)

        return graph


def persist_kekaumenos_graph() -> None:
    kekaumenos_graph: Graph = generate_kekaumenos_graph()
    kekaumenos_path = output / "kekaumenos/kekaumenos_graph.ttl"

    with open(kekaumenos_path, "w") as f:  # type: ignore
        f.write(kekaumenos_graph.serialize())


persist_kekaumenos_graph()
