"""Connector registry: only adapters listed here are executable."""

from fungis_bio_break.connectors.alphafold import AlphaFoldConnector
from fungis_bio_break.connectors.bacdive import BacDiveConnector
from fungis_bio_break.connectors.base import BaseConnector
from fungis_bio_break.connectors.chebi import ChEBIConnector
from fungis_bio_break.connectors.checklistbank import ChecklistBankConnector
from fungis_bio_break.connectors.chembl import ChEMBLConnector
from fungis_bio_break.connectors.clinicaltrials_gov import ClinicalTrialsGovConnector
from fungis_bio_break.connectors.crossref import CrossrefConnector
from fungis_bio_break.connectors.dailymed import DailyMedConnector
from fungis_bio_break.connectors.europe_pmc import EuropePMCConnector
from fungis_bio_break.connectors.fda_crl import FDACRLArchiveConnector
from fungis_bio_break.connectors.gbif import GBIFConnector
from fungis_bio_break.connectors.globi import GloBIConnector
from fungis_bio_break.connectors.gnverifier import GlobalNamesVerifierConnector
from fungis_bio_break.connectors.huggingface_hub import HuggingFaceHubConnector
from fungis_bio_break.connectors.inaturalist import INaturalistConnector
from fungis_bio_break.connectors.interpro import InterProConnector
from fungis_bio_break.connectors.mediadive import MediaDiveConnector
from fungis_bio_break.connectors.ncbi_taxonomy import NCBITaxonomyConnector
from fungis_bio_break.connectors.openalex import OpenAlexConnector
from fungis_bio_break.connectors.openfda import OpenFDAConnector
from fungis_bio_break.connectors.pubchem import PubChemConnector
from fungis_bio_break.connectors.pubmed import PubMedConnector
from fungis_bio_break.connectors.rcsb_pdb import RCSBPDBConnector
from fungis_bio_break.connectors.rxnorm import RxNormConnector
from fungis_bio_break.connectors.straininfo import StrainInfoConnector
from fungis_bio_break.connectors.uniprot import UniProtConnector

CONNECTORS: dict[str, type[BaseConnector]] = {
    "alphafold-db": AlphaFoldConnector,
    "bacdive": BacDiveConnector,
    "chebi": ChEBIConnector,
    "checklistbank": ChecklistBankConnector,
    "chembl": ChEMBLConnector,
    "clinicaltrials-gov": ClinicalTrialsGovConnector,
    "crossref": CrossrefConnector,
    "dailymed": DailyMedConnector,
    "europe-pmc": EuropePMCConnector,
    "fda-crl-archive": FDACRLArchiveConnector,
    "gbif": GBIFConnector,
    "global-names-verifier": GlobalNamesVerifierConnector,
    "globi": GloBIConnector,
    "huggingface-hub": HuggingFaceHubConnector,
    "inaturalist": INaturalistConnector,
    "interpro": InterProConnector,
    "mediadive": MediaDiveConnector,
    "ncbi-taxonomy": NCBITaxonomyConnector,
    "openalex": OpenAlexConnector,
    "openfda": OpenFDAConnector,
    "pubchem": PubChemConnector,
    "pubmed": PubMedConnector,
    "rcsb-pdb": RCSBPDBConnector,
    "rxnorm": RxNormConnector,
    "straininfo": StrainInfoConnector,
    "uniprot": UniProtConnector,
}


def connector_for(source_id: str) -> BaseConnector:
    try:
        return CONNECTORS[source_id]()
    except KeyError as exc:
        raise ValueError(f"No executable connector is registered for '{source_id}'") from exc
