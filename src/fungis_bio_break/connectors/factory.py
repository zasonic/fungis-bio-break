"""Connector registry: only adapters listed here are executable."""

from fungis_bio_break.connectors.alphafold import AlphaFoldConnector
from fungis_bio_break.connectors.bacdive import BacDiveConnector
from fungis_bio_break.connectors.base import BaseConnector
from fungis_bio_break.connectors.europe_pmc import EuropePMCConnector
from fungis_bio_break.connectors.gbif import GBIFConnector
from fungis_bio_break.connectors.ncbi_taxonomy import NCBITaxonomyConnector
from fungis_bio_break.connectors.pubchem import PubChemConnector
from fungis_bio_break.connectors.rcsb_pdb import RCSBPDBConnector
from fungis_bio_break.connectors.uniprot import UniProtConnector

CONNECTORS: dict[str, type[BaseConnector]] = {
    "alphafold-db": AlphaFoldConnector,
    "bacdive": BacDiveConnector,
    "europe-pmc": EuropePMCConnector,
    "gbif": GBIFConnector,
    "ncbi-taxonomy": NCBITaxonomyConnector,
    "pubchem": PubChemConnector,
    "rcsb-pdb": RCSBPDBConnector,
    "uniprot": UniProtConnector,
}


def connector_for(source_id: str) -> BaseConnector:
    try:
        return CONNECTORS[source_id]()
    except KeyError as exc:
        raise ValueError(f"No executable connector is registered for '{source_id}'") from exc
