# Fungal data source atlas

> Generated from `registry/sources.yaml`. Edit the YAML, not this file.

This atlas is a routing layer, not a claim that every resource has the same scope, quality,
license, or taxonomic interpretation. `registry-only` means no executable adapter is shipped;
it does not mean the resource is less valuable. License fields marked for verification must be
checked against the upstream release before redistribution.

## Connector status

- **live:** taxon-oriented API query implemented.
- **lookup:** identifier/compound lookup implemented.
- **download-only:** use the upstream versioned download; no live adapter is implied.
- **registry-only:** reviewed routing metadata; implementation has not been verified.

## Sources by modality

### Bioactivity

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChEMBL](https://www.ebi.ac.uk/chembl/) | mixed | none | `registry-only` | `ChEMBL compound ID`, `target ID`, `assay ID`, `activity ID` | CC BY-SA 3.0; review calculated-property cautions and release attribution |
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) | api | none | `lookup` | `CID`, `InChIKey`, `SID`, `AID` | [unverified] Review PubChem data-use notices and depositor-specific content |

### Biosynthetic Gene Clusters

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [MIBiG](https://mibig.secondarymetabolites.org/) | download | unknown | `download-only` | `MIBiG BGC accession`, `INSDC locus accession` | [unverified] Verify MIBiG release terms and linked sequence-record rights |

### Chemistry

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChEBI](https://www.ebi.ac.uk/chebi/) | mixed | none | `registry-only` | `ChEBI ID`, `InChIKey` | [unverified] Verify current ChEBI license and release attribution |
| [ChEMBL](https://www.ebi.ac.uk/chembl/) | mixed | none | `registry-only` | `ChEMBL compound ID`, `target ID`, `assay ID`, `activity ID` | CC BY-SA 3.0; review calculated-property cautions and release attribution |
| [LOTUS Natural Products](https://lotus.naturalproducts.net/) | download | unknown | `download-only` | `LOTUS record`, `InChIKey`, `Wikidata QID`, `DOI` | [unverified] Verify LOTUS release and contributing-source licenses before redistribution |
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) | api | none | `lookup` | `CID`, `InChIKey`, `SID`, `AID` | [unverified] Review PubChem data-use notices and depositor-specific content |

### Citizen Science

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [iNaturalist](https://www.inaturalist.org/) | api | varies | `registry-only` | `observation ID`, `taxon ID`, `photo ID` | Observation and media licenses are record-specific; verify each item |
| [Mushroom Observer](https://mushroomobserver.org/) | api | varies | `registry-only` | `observation ID`, `name ID`, `image ID` | [unverified] Check observation, image, and API terms separately |

### Comparative Genomics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Ensembl Fungi](https://fungi.ensembl.org/) | mixed | none | `registry-only` | `Ensembl gene/protein ID`, `assembly accession` | [unverified] Ensembl software/data and third-party source terms must be distinguished |

### Compounds

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChEBI](https://www.ebi.ac.uk/chebi/) | mixed | none | `registry-only` | `ChEBI ID`, `InChIKey` | [unverified] Verify current ChEBI license and release attribution |
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) | api | none | `lookup` | `CID`, `InChIKey`, `SID`, `AID` | [unverified] Review PubChem data-use notices and depositor-specific content |

### Culture Collections

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ARS Culture Collection (NRRL)](https://apps.ars.usda.gov/nrrl/) | web | varies | `registry-only` | `NRRL strain number` | [unverified] Check catalog data and material-transfer terms separately |
| [ATCC](https://www.atcc.org/) | web | varies | `registry-only` | `ATCC catalog/strain number` | [unverified] Commercial catalog, website, sequence, and material-transfer terms require review |
| [Fungal Genetics Stock Center](https://www.fgsc.net/) | web | varies | `registry-only` | `FGSC accession`, `strain/genetic-stock identifier` | [unverified] Catalog data and strain/material terms require separate verification |
| [Westerdijk Fungal Biodiversity Institute Collections](https://wi.knaw.nl/Collection) | web | varies | `registry-only` | `CBS strain number`, `collection accession` | [unverified] Catalog, strain data, ordering, and material-transfer terms differ |

### Datasets

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Expression Atlas](https://www.ebi.ac.uk/gxa/home) | mixed | none | `registry-only` | `E-MTAB/E-GEOD accession`, `gene ID` | [unverified] Verify Expression Atlas and source-study reuse terms |
| [NCBI Gene Expression Omnibus](https://www.ncbi.nlm.nih.gov/geo/) | mixed | none | `registry-only` | `GSE`, `GSM`, `GPL`, `SRA accession` | [unverified] Review GEO data-use and submitter-specific terms |

### Domains

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [InterPro](https://www.ebi.ac.uk/interpro/) | api | none | `registry-only` | `InterPro entry`, `member-database signature` | [unverified] Verify EBI/InterPro terms and member-database attribution |

### Ecology

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [FunFun / traitecoevo fungaltraits](https://github.com/traitecoevo/fungaltraits) | download | none | `download-only` | `taxon name`, `Zenodo release DOI` | [unverified] Verify each versioned data release and its Zenodo metadata |
| [FungalTraits](https://doi.org/10.1186/s13225-020-00466-2) | download | none | `download-only` | `taxon name`, `source citation`, `trait record` | [unverified] Verify data-release license and cite the associated versioned Zenodo release |
| [FUNGuild](https://github.com/UMNFuN/FUNGuild) | download | none | `registry-only` | `taxon name`, `guild`, `trophic mode` | No LICENSE file was found in the official repository at review; obtain permission before redistribution |
| [Global Biotic Interactions](https://www.globalbioticinteractions.org/) | mixed | none | `registry-only` | `interaction statement`, `source taxon ID`, `DOI` | [unverified] Check GloBI and each contributing dataset license |

### Environmental Dna

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [European Nucleotide Archive](https://www.ebi.ac.uk/ena/browser/home) | api | varies | `registry-only` | `INSDC accession`, `study accession`, `sample accession` | [unverified] Review ENA terms and submitter metadata |
| [GlobalFungi](https://globalfungi.com/) | api | none | `registry-only` | `sequence variant`, `sample ID`, `study ID`, `UNITE SH` | [unverified] Verify current GlobalFungi release terms; third-party mirrors may assert different terms |
| [MGnify](https://www.ebi.ac.uk/metagenomics) | api | varies | `registry-only` | `MGnify study`, `sample`, `analysis`, `assembly accession` | [unverified] Check MGnify/ENA terms and study-specific access |
| [MycoDiversity Database](https://mycodiversity.liacs.nl/) | web | unknown | `registry-only` | `UNITE SH`, `BioProject`, `BioSample`, `SRA accession` | [unverified] No explicit bulk-data license was verified |
| [NCBI Sequence Read Archive](https://www.ncbi.nlm.nih.gov/sra) | mixed | varies | `registry-only` | `SRR`, `SRS`, `SRP`, `BioSample`, `BioProject` | [unverified] Public and controlled-access content differ; verify study and sample terms |
| [SILVA rRNA Database](https://www.arb-silva.de/) | download | varies | `download-only` | `SILVA accession`, `sequence ID`, `taxon path` | [unverified] Verify license for the exact SILVA release and subset |
| [UNITE Community](https://unite.ut.ee/) | download | varies | `download-only` | `UNITE Species Hypothesis DOI`, `SH code`, `INSDC accession` | Database CC BY-SA 4.0; website text CC BY-SA 3.0; verify exact release attribution |

### Enzymes

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [BRENDA](https://www.brenda-enzymes.org/) | mixed | required | `registry-only` | `EC number`, `BRENDA enzyme/organism record` | [unverified] Registration and academic/commercial reuse conditions require explicit review |
| [CAZy](https://www.cazy.org/) | web | varies | `registry-only` | `CAZy family`, `GenBank accession`, `protein ID` | [unverified] Verify CAZy download, citation, and redistribution conditions |
| [KEGG](https://www.genome.jp/kegg/) | api | varies | `registry-only` | `KEGG organism`, `gene`, `compound`, `pathway`, `KO` | [unverified] KEGG API, FTP, academic, and commercial use have distinct conditions |
| [MetaCyc / BioCyc](https://metacyc.org/) | mixed | required | `registry-only` | `BioCyc pathway/reaction/compound ID` | [unverified] BioCyc/MetaCyc access and redistribution terms require review |

### Evidence

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Europe PMC](https://europepmc.org/) | api | none | `live` | `PMID`, `PMCID`, `DOI`, `Europe PMC source/ID` | Article, abstract, full-text, and metadata rights vary by publisher and OA subset |
| [PubMed / PubMed Central](https://pubmed.ncbi.nlm.nih.gov/) | api | optional | `registry-only` | `PMID`, `PMCID`, `DOI` | Citations, abstracts, and PMC full text have different reuse rights |

### Experimental Data

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [RCSB Protein Data Bank](https://www.rcsb.org/) | api | none | `live` | `PDB ID`, `entity ID`, `chain ID`, `UniProt accession` | PDB archive/API data CC0 1.0, except integrated external-resource content retains provider terms |

### Expression

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [European Nucleotide Archive](https://www.ebi.ac.uk/ena/browser/home) | api | varies | `registry-only` | `INSDC accession`, `study accession`, `sample accession` | [unverified] Review ENA terms and submitter metadata |
| [Expression Atlas](https://www.ebi.ac.uk/gxa/home) | mixed | none | `registry-only` | `E-MTAB/E-GEOD accession`, `gene ID` | [unverified] Verify Expression Atlas and source-study reuse terms |
| [FungiDB / VEuPathDB](https://fungidb.org/) | mixed | required | `registry-only` | `gene ID`, `organism/strain`, `dataset ID` | Mirroring/redistribution requires express permission; current data-use and subscription terms apply |
| [JGI MycoCosm](https://mycocosm.jgi.doe.gov/mycocosm/home) | mixed | varies | `registry-only` | `JGI genome/portal ID`, `gene model`, `BioProject` | Public-release JGI data and restricted/third-party material have distinct policy requirements |
| [NCBI Gene Expression Omnibus](https://www.ncbi.nlm.nih.gov/geo/) | mixed | none | `registry-only` | `GSE`, `GSM`, `GPL`, `SRA accession` | [unverified] Review GEO data-use and submitter-specific terms |
| [NCBI Sequence Read Archive](https://www.ncbi.nlm.nih.gov/sra) | mixed | varies | `registry-only` | `SRR`, `SRS`, `SRP`, `BioSample`, `BioProject` | [unverified] Public and controlled-access content differ; verify study and sample terms |

### Functional Annotation

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [BRENDA](https://www.brenda-enzymes.org/) | mixed | required | `registry-only` | `EC number`, `BRENDA enzyme/organism record` | [unverified] Registration and academic/commercial reuse conditions require explicit review |
| [CAZy](https://www.cazy.org/) | web | varies | `registry-only` | `CAZy family`, `GenBank accession`, `protein ID` | [unverified] Verify CAZy download, citation, and redistribution conditions |
| [InterPro](https://www.ebi.ac.uk/interpro/) | api | none | `registry-only` | `InterPro entry`, `member-database signature` | [unverified] Verify EBI/InterPro terms and member-database attribution |
| [UniProtKB](https://www.uniprot.org/) | api | none | `live` | `UniProt accession`, `entry name`, `NCBI taxon ID` | Creative Commons Attribution 4.0; verify current UniProt copyright notice |

### Genetics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Fungal Genetics Stock Center](https://www.fgsc.net/) | web | varies | `registry-only` | `FGSC accession`, `strain/genetic-stock identifier` | [unverified] Catalog data and strain/material terms require separate verification |

### Genomics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Candida Genome Database](https://www.candidagenome.org/) | mixed | unknown | `registry-only` | `CGD ID`, `gene/locus name` | [unverified] Verify CGD download and attribution terms |
| [Ensembl Fungi](https://fungi.ensembl.org/) | mixed | none | `registry-only` | `Ensembl gene/protein ID`, `assembly accession` | [unverified] Ensembl software/data and third-party source terms must be distinguished |
| [FungiDB / VEuPathDB](https://fungidb.org/) | mixed | required | `registry-only` | `gene ID`, `organism/strain`, `dataset ID` | Mirroring/redistribution requires express permission; current data-use and subscription terms apply |
| [JGI MycoCosm](https://mycocosm.jgi.doe.gov/mycocosm/home) | mixed | varies | `registry-only` | `JGI genome/portal ID`, `gene model`, `BioProject` | Public-release JGI data and restricted/third-party material have distinct policy requirements |
| [KEGG](https://www.genome.jp/kegg/) | api | varies | `registry-only` | `KEGG organism`, `gene`, `compound`, `pathway`, `KO` | [unverified] KEGG API, FTP, academic, and commercial use have distinct conditions |
| [MIBiG](https://mibig.secondarymetabolites.org/) | download | unknown | `download-only` | `MIBiG BGC accession`, `INSDC locus accession` | [unverified] Verify MIBiG release terms and linked sequence-record rights |
| [NCBI Datasets](https://www.ncbi.nlm.nih.gov/datasets/) | mixed | optional | `registry-only` | `assembly accession`, `BioProject`, `BioSample`, `taxon ID` | [unverified] Review NCBI data-use and submitter-specific terms |
| [NCBI Taxonomy](https://www.ncbi.nlm.nih.gov/taxonomy) | api | optional | `live` | `NCBI Taxonomy ID` | [unverified] Review NCBI disclaimers and submitter-specific rights |
| [Saccharomyces Genome Database](https://www.yeastgenome.org/) | mixed | unknown | `registry-only` | `SGD ID`, `systematic gene name`, `locus ID` | [unverified] Verify SGD download and attribution terms |

### Identifiers

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Crossref](https://www.crossref.org/) | api | optional | `registry-only` | `DOI`, `ISSN` | Crossref-generated metadata is open; abstracts and linked full text retain publisher/author rights |
| [Wikidata](https://www.wikidata.org/) | api | none | `registry-only` | `Wikidata QID`, `external-ID property`, `taxon name` | Wikidata structured data is CC0; references and linked media retain their own rights |

### Images

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [GBIF](https://www.gbif.org/) | api | none | `live` | `GBIF taxon key`, `occurrence ID`, `dataset key`, `DOI` | Occurrence/dataset licenses vary; retain dataset attribution and license |
| [iNaturalist](https://www.inaturalist.org/) | api | varies | `registry-only` | `observation ID`, `taxon ID`, `photo ID` | Observation and media licenses are record-specific; verify each item |
| [Mushroom Observer](https://mushroomobserver.org/) | api | varies | `registry-only` | `observation ID`, `name ID`, `image ID` | [unverified] Check observation, image, and API terms separately |
| [MyCoPortal](https://mycoportal.org/portal/) | download | varies | `registry-only` | `Symbiota occid`, `occurrenceID`, `catalogNumber` | Central policy restricts redistribution; use only per-dataset explicitly licensed exports |
| [U.S. National Fungus Collections (BPI)](https://biocollections.ars.usda.gov/collections/misc/collprofiles.php?collid=7) | download | none | `download-only` | `BPI catalogue number`, `occurrenceID` | CC0 for the official GBIF dataset; verify release and media rights separately |

### Infrastructure

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChecklistBank](https://www.checklistbank.org/) | mixed | varies | `registry-only` | `dataset key`, `taxon ID`, `release DOI` | Platform and hosted checklist rights differ; inspect each dataset |
| [Nomer](https://github.com/globalbioticinteractions/nomer) | download | none | `registry-only` | `source taxon ID`, `matched name`, `checklist release` | [unverified] Verify software and each offline taxonomy index license separately |

### Interactions

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Global Biotic Interactions](https://www.globalbioticinteractions.org/) | mixed | none | `registry-only` | `interaction statement`, `source taxon ID`, `DOI` | [unverified] Check GloBI and each contributing dataset license |
| [PHI-base](https://www.phi-base.org/) | download | unknown | `download-only` | `PHI-base accession`, `gene ID`, `interaction ID` | [unverified] Verify current PHI-base release license and citation requirements |

### Kinetics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [BRENDA](https://www.brenda-enzymes.org/) | mixed | required | `registry-only` | `EC number`, `BRENDA enzyme/organism record` | [unverified] Registration and academic/commercial reuse conditions require explicit review |

### Knowledge Graph

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Wikidata](https://www.wikidata.org/) | api | none | `registry-only` | `Wikidata QID`, `external-ID property`, `taxon name` | Wikidata structured data is CC0; references and linked media retain their own rights |

### Literature

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Candida Genome Database](https://www.candidagenome.org/) | mixed | unknown | `registry-only` | `CGD ID`, `gene/locus name` | [unverified] Verify CGD download and attribution terms |
| [Crossref](https://www.crossref.org/) | api | optional | `registry-only` | `DOI`, `ISSN` | Crossref-generated metadata is open; abstracts and linked full text retain publisher/author rights |
| [Europe PMC](https://europepmc.org/) | api | none | `live` | `PMID`, `PMCID`, `DOI`, `Europe PMC source/ID` | Article, abstract, full-text, and metadata rights vary by publisher and OA subset |
| [PubMed / PubMed Central](https://pubmed.ncbi.nlm.nih.gov/) | api | optional | `registry-only` | `PMID`, `PMCID`, `DOI` | Citations, abstracts, and PMC full text have different reuse rights |
| [Saccharomyces Genome Database](https://www.yeastgenome.org/) | mixed | unknown | `registry-only` | `SGD ID`, `systematic gene name`, `locus ID` | [unverified] Verify SGD download and attribution terms |

### Metabolites

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [LOTUS Natural Products](https://lotus.naturalproducts.net/) | download | unknown | `download-only` | `LOTUS record`, `InChIKey`, `Wikidata QID`, `DOI` | [unverified] Verify LOTUS release and contributing-source licenses before redistribution |
| [MetaCyc / BioCyc](https://metacyc.org/) | mixed | required | `registry-only` | `BioCyc pathway/reaction/compound ID` | [unverified] BioCyc/MetaCyc access and redistribution terms require review |
| [MIBiG](https://mibig.secondarymetabolites.org/) | download | unknown | `download-only` | `MIBiG BGC accession`, `INSDC locus accession` | [unverified] Verify MIBiG release terms and linked sequence-record rights |

### Metagenomics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [MGnify](https://www.ebi.ac.uk/metagenomics) | api | varies | `registry-only` | `MGnify study`, `sample`, `analysis`, `assembly accession` | [unverified] Check MGnify/ENA terms and study-specific access |

### Name Resolution

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Global Names Verifier](https://verifier.globalnames.org/) | api | none | `registry-only` | `input name ID`, `matched name string`, `data-source ID` | [unverified] Verify service output, underlying checklist, and software licenses separately |
| [Nomer](https://github.com/globalbioticinteractions/nomer) | download | none | `registry-only` | `source taxon ID`, `matched name`, `checklist release` | [unverified] Verify software and each offline taxonomy index license separately |

### Nomenclature

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Catalogue of Life](https://www.catalogueoflife.org/) | mixed | varies | `download-only` | `COL taxon ID`, `checklist release` | CC BY 4.0 unless otherwise indicated; inspect contributing-source metadata |
| [ChecklistBank](https://www.checklistbank.org/) | mixed | varies | `registry-only` | `dataset key`, `taxon ID`, `release DOI` | Platform and hosted checklist rights differ; inspect each dataset |
| [Fungal Names](https://nmdc.cn/fungalnames/) | api | none | `registry-only` | `FN identifier`, `fungal name` | [unverified] Data reuse and redistribution terms were not verified |
| [Index Fungorum](https://www.indexfungorum.org/) | api | none | `registry-only` | `Index Fungorum record`, `fungal name` | [unverified] Verify current reuse and automated-access terms |
| [MycoBank](https://www.mycobank.org/) | api | required | `registry-only` | `MycoBank number`, `fungal name` | [unverified] Verify current MycoBank terms and permitted bulk access before reuse |
| [Species Fungorum](https://www.speciesfungorum.org/) | mixed | none | `download-only` | `Species Fungorum record`, `fungal name` | CC BY 4.0 for the official Species Fungorum Plus GBIF dataset; verify release |

### Occurrences

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [GBIF](https://www.gbif.org/) | api | none | `live` | `GBIF taxon key`, `occurrence ID`, `dataset key`, `DOI` | Occurrence/dataset licenses vary; retain dataset attribution and license |
| [GlobalFungi](https://globalfungi.com/) | api | none | `registry-only` | `sequence variant`, `sample ID`, `study ID`, `UNITE SH` | [unverified] Verify current GlobalFungi release terms; third-party mirrors may assert different terms |
| [iNaturalist](https://www.inaturalist.org/) | api | varies | `registry-only` | `observation ID`, `taxon ID`, `photo ID` | Observation and media licenses are record-specific; verify each item |
| [LOTUS Natural Products](https://lotus.naturalproducts.net/) | download | unknown | `download-only` | `LOTUS record`, `InChIKey`, `Wikidata QID`, `DOI` | [unverified] Verify LOTUS release and contributing-source licenses before redistribution |
| [Mushroom Observer](https://mushroomobserver.org/) | api | varies | `registry-only` | `observation ID`, `name ID`, `image ID` | [unverified] Check observation, image, and API terms separately |
| [MycoDiversity Database](https://mycodiversity.liacs.nl/) | web | unknown | `registry-only` | `UNITE SH`, `BioProject`, `BioSample`, `SRA accession` | [unverified] No explicit bulk-data license was verified |
| [MyCoPortal](https://mycoportal.org/portal/) | download | varies | `registry-only` | `Symbiota occid`, `occurrenceID`, `catalogNumber` | Central policy restricts redistribution; use only per-dataset explicitly licensed exports |
| [U.S. National Fungus Collections (BPI)](https://biocollections.ars.usda.gov/collections/misc/collprofiles.php?collid=7) | download | none | `download-only` | `BPI catalogue number`, `occurrenceID` | CC0 for the official GBIF dataset; verify release and media rights separately |

### Ontology

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChEBI](https://www.ebi.ac.uk/chebi/) | mixed | none | `registry-only` | `ChEBI ID`, `InChIKey` | [unverified] Verify current ChEBI license and release attribution |

### Pathogen Host

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [PHI-base](https://www.phi-base.org/) | download | unknown | `download-only` | `PHI-base accession`, `gene ID`, `interaction ID` | [unverified] Verify current PHI-base release license and citation requirements |

### Pathways

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [KEGG](https://www.genome.jp/kegg/) | api | varies | `registry-only` | `KEGG organism`, `gene`, `compound`, `pathway`, `KO` | [unverified] KEGG API, FTP, academic, and commercial use have distinct conditions |
| [MetaCyc / BioCyc](https://metacyc.org/) | mixed | required | `registry-only` | `BioCyc pathway/reaction/compound ID` | [unverified] BioCyc/MetaCyc access and redistribution terms require review |

### Phenotypes

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Candida Genome Database](https://www.candidagenome.org/) | mixed | unknown | `registry-only` | `CGD ID`, `gene/locus name` | [unverified] Verify CGD download and attribution terms |
| [FungiDB / VEuPathDB](https://fungidb.org/) | mixed | required | `registry-only` | `gene ID`, `organism/strain`, `dataset ID` | Mirroring/redistribution requires express permission; current data-use and subscription terms apply |
| [PHI-base](https://www.phi-base.org/) | download | unknown | `download-only` | `PHI-base accession`, `gene ID`, `interaction ID` | [unverified] Verify current PHI-base release license and citation requirements |
| [Saccharomyces Genome Database](https://www.yeastgenome.org/) | mixed | unknown | `registry-only` | `SGD ID`, `systematic gene name`, `locus ID` | [unverified] Verify SGD download and attribution terms |

### Phylogeny

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Open Tree Taxonomy](https://tree.opentreeoflife.org/about/taxonomy-version) | mixed | none | `registry-only` | `OTT ID`, `source taxon ID` | [unverified] Taxonomy combines sources; verify release and upstream attribution |

### Predictions

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [AlphaFold Protein Structure Database](https://alphafold.ebi.ac.uk/) | api | none | `lookup` | `UniProt accession`, `model entry ID`, `model version` | Standard structure predictions returned by this connector are CC BY 4.0; AlphaFold Kinome is CC BY-NC 4.0 and outside this connector's scope; verify current terms |

### Proteins

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [AlphaFold Protein Structure Database](https://alphafold.ebi.ac.uk/) | api | none | `lookup` | `UniProt accession`, `model entry ID`, `model version` | Standard structure predictions returned by this connector are CC BY 4.0; AlphaFold Kinome is CC BY-NC 4.0 and outside this connector's scope; verify current terms |
| [Candida Genome Database](https://www.candidagenome.org/) | mixed | unknown | `registry-only` | `CGD ID`, `gene/locus name` | [unverified] Verify CGD download and attribution terms |
| [CAZy](https://www.cazy.org/) | web | varies | `registry-only` | `CAZy family`, `GenBank accession`, `protein ID` | [unverified] Verify CAZy download, citation, and redistribution conditions |
| [Ensembl Fungi](https://fungi.ensembl.org/) | mixed | none | `registry-only` | `Ensembl gene/protein ID`, `assembly accession` | [unverified] Ensembl software/data and third-party source terms must be distinguished |
| [FungiDB / VEuPathDB](https://fungidb.org/) | mixed | required | `registry-only` | `gene ID`, `organism/strain`, `dataset ID` | Mirroring/redistribution requires express permission; current data-use and subscription terms apply |
| [InterPro](https://www.ebi.ac.uk/interpro/) | api | none | `registry-only` | `InterPro entry`, `member-database signature` | [unverified] Verify EBI/InterPro terms and member-database attribution |
| [RCSB Protein Data Bank](https://www.rcsb.org/) | api | none | `live` | `PDB ID`, `entity ID`, `chain ID`, `UniProt accession` | PDB archive/API data CC0 1.0, except integrated external-resource content retains provider terms |
| [Saccharomyces Genome Database](https://www.yeastgenome.org/) | mixed | unknown | `registry-only` | `SGD ID`, `systematic gene name`, `locus ID` | [unverified] Verify SGD download and attribution terms |
| [UniProtKB](https://www.uniprot.org/) | api | none | `live` | `UniProt accession`, `entry name`, `NCBI taxon ID` | Creative Commons Attribution 4.0; verify current UniProt copyright notice |

### Provenance

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Global Biotic Interactions](https://www.globalbioticinteractions.org/) | mixed | none | `registry-only` | `interaction statement`, `source taxon ID`, `DOI` | [unverified] Check GloBI and each contributing dataset license |

### Sequences

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Barcode of Life Data System](https://www.boldsystems.org/) | api | varies | `registry-only` | `BOLD process ID`, `BIN`, `specimen ID`, `INSDC accession` | [unverified] Check BOLD terms and record-level submitter permissions |
| [European Nucleotide Archive](https://www.ebi.ac.uk/ena/browser/home) | api | varies | `registry-only` | `INSDC accession`, `study accession`, `sample accession` | [unverified] Review ENA terms and submitter metadata |
| [JGI MycoCosm](https://mycocosm.jgi.doe.gov/mycocosm/home) | mixed | varies | `registry-only` | `JGI genome/portal ID`, `gene model`, `BioProject` | Public-release JGI data and restricted/third-party material have distinct policy requirements |
| [MGnify](https://www.ebi.ac.uk/metagenomics) | api | varies | `registry-only` | `MGnify study`, `sample`, `analysis`, `assembly accession` | [unverified] Check MGnify/ENA terms and study-specific access |
| [MycoDiversity Database](https://mycodiversity.liacs.nl/) | web | unknown | `registry-only` | `UNITE SH`, `BioProject`, `BioSample`, `SRA accession` | [unverified] No explicit bulk-data license was verified |
| [MyCoPortal](https://mycoportal.org/portal/) | download | varies | `registry-only` | `Symbiota occid`, `occurrenceID`, `catalogNumber` | Central policy restricts redistribution; use only per-dataset explicitly licensed exports |
| [NCBI Datasets](https://www.ncbi.nlm.nih.gov/datasets/) | mixed | optional | `registry-only` | `assembly accession`, `BioProject`, `BioSample`, `taxon ID` | [unverified] Review NCBI data-use and submitter-specific terms |
| [NCBI Sequence Read Archive](https://www.ncbi.nlm.nih.gov/sra) | mixed | varies | `registry-only` | `SRR`, `SRS`, `SRP`, `BioSample`, `BioProject` | [unverified] Public and controlled-access content differ; verify study and sample terms |
| [SILVA rRNA Database](https://www.arb-silva.de/) | download | varies | `download-only` | `SILVA accession`, `sequence ID`, `taxon path` | [unverified] Verify license for the exact SILVA release and subset |
| [UniProtKB](https://www.uniprot.org/) | api | none | `live` | `UniProt accession`, `entry name`, `NCBI taxon ID` | Creative Commons Attribution 4.0; verify current UniProt copyright notice |
| [UNITE Community](https://unite.ut.ee/) | download | varies | `download-only` | `UNITE Species Hypothesis DOI`, `SH code`, `INSDC accession` | Database CC BY-SA 4.0; website text CC BY-SA 3.0; verify exact release attribution |

### Specimens

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ARS Culture Collection (NRRL)](https://apps.ars.usda.gov/nrrl/) | web | varies | `registry-only` | `NRRL strain number` | [unverified] Check catalog data and material-transfer terms separately |
| [ATCC](https://www.atcc.org/) | web | varies | `registry-only` | `ATCC catalog/strain number` | [unverified] Commercial catalog, website, sequence, and material-transfer terms require review |
| [Barcode of Life Data System](https://www.boldsystems.org/) | api | varies | `registry-only` | `BOLD process ID`, `BIN`, `specimen ID`, `INSDC accession` | [unverified] Check BOLD terms and record-level submitter permissions |
| [GBIF](https://www.gbif.org/) | api | none | `live` | `GBIF taxon key`, `occurrence ID`, `dataset key`, `DOI` | Occurrence/dataset licenses vary; retain dataset attribution and license |
| [MyCoPortal](https://mycoportal.org/portal/) | download | varies | `registry-only` | `Symbiota occid`, `occurrenceID`, `catalogNumber` | Central policy restricts redistribution; use only per-dataset explicitly licensed exports |
| [U.S. National Fungus Collections (BPI)](https://biocollections.ars.usda.gov/collections/misc/collprofiles.php?collid=7) | download | none | `download-only` | `BPI catalogue number`, `occurrenceID` | CC0 for the official GBIF dataset; verify release and media rights separately |
| [Westerdijk Fungal Biodiversity Institute Collections](https://wi.knaw.nl/Collection) | web | varies | `registry-only` | `CBS strain number`, `collection accession` | [unverified] Catalog, strain data, ordering, and material-transfer terms differ |

### Strains

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Fungal Genetics Stock Center](https://www.fgsc.net/) | web | varies | `registry-only` | `FGSC accession`, `strain/genetic-stock identifier` | [unverified] Catalog data and strain/material terms require separate verification |

### Structures

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [AlphaFold Protein Structure Database](https://alphafold.ebi.ac.uk/) | api | none | `lookup` | `UniProt accession`, `model entry ID`, `model version` | Standard structure predictions returned by this connector are CC BY 4.0; AlphaFold Kinome is CC BY-NC 4.0 and outside this connector's scope; verify current terms |
| [RCSB Protein Data Bank](https://www.rcsb.org/) | api | none | `live` | `PDB ID`, `entity ID`, `chain ID`, `UniProt accession` | PDB archive/API data CC0 1.0, except integrated external-resource content retains provider terms |

### Targets

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [ChEMBL](https://www.ebi.ac.uk/chembl/) | mixed | none | `registry-only` | `ChEMBL compound ID`, `target ID`, `assay ID`, `activity ID` | CC BY-SA 3.0; review calculated-property cautions and release attribution |

### Taxonomy

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Barcode of Life Data System](https://www.boldsystems.org/) | api | varies | `registry-only` | `BOLD process ID`, `BIN`, `specimen ID`, `INSDC accession` | [unverified] Check BOLD terms and record-level submitter permissions |
| [Catalogue of Life](https://www.catalogueoflife.org/) | mixed | varies | `download-only` | `COL taxon ID`, `checklist release` | CC BY 4.0 unless otherwise indicated; inspect contributing-source metadata |
| [ChecklistBank](https://www.checklistbank.org/) | mixed | varies | `registry-only` | `dataset key`, `taxon ID`, `release DOI` | Platform and hosted checklist rights differ; inspect each dataset |
| [Fungal Names](https://nmdc.cn/fungalnames/) | api | none | `registry-only` | `FN identifier`, `fungal name` | [unverified] Data reuse and redistribution terms were not verified |
| [GBIF](https://www.gbif.org/) | api | none | `live` | `GBIF taxon key`, `occurrence ID`, `dataset key`, `DOI` | Occurrence/dataset licenses vary; retain dataset attribution and license |
| [Global Names Verifier](https://verifier.globalnames.org/) | api | none | `registry-only` | `input name ID`, `matched name string`, `data-source ID` | [unverified] Verify service output, underlying checklist, and software licenses separately |
| [Index Fungorum](https://www.indexfungorum.org/) | api | none | `registry-only` | `Index Fungorum record`, `fungal name` | [unverified] Verify current reuse and automated-access terms |
| [Mushroom Observer](https://mushroomobserver.org/) | api | varies | `registry-only` | `observation ID`, `name ID`, `image ID` | [unverified] Check observation, image, and API terms separately |
| [MycoBank](https://www.mycobank.org/) | api | required | `registry-only` | `MycoBank number`, `fungal name` | [unverified] Verify current MycoBank terms and permitted bulk access before reuse |
| [NCBI Datasets](https://www.ncbi.nlm.nih.gov/datasets/) | mixed | optional | `registry-only` | `assembly accession`, `BioProject`, `BioSample`, `taxon ID` | [unverified] Review NCBI data-use and submitter-specific terms |
| [NCBI Taxonomy](https://www.ncbi.nlm.nih.gov/taxonomy) | api | optional | `live` | `NCBI Taxonomy ID` | [unverified] Review NCBI disclaimers and submitter-specific rights |
| [Nomer](https://github.com/globalbioticinteractions/nomer) | download | none | `registry-only` | `source taxon ID`, `matched name`, `checklist release` | [unverified] Verify software and each offline taxonomy index license separately |
| [Open Tree Taxonomy](https://tree.opentreeoflife.org/about/taxonomy-version) | mixed | none | `registry-only` | `OTT ID`, `source taxon ID` | [unverified] Taxonomy combines sources; verify release and upstream attribution |
| [SILVA rRNA Database](https://www.arb-silva.de/) | download | varies | `download-only` | `SILVA accession`, `sequence ID`, `taxon path` | [unverified] Verify license for the exact SILVA release and subset |
| [Species Fungorum](https://www.speciesfungorum.org/) | mixed | none | `download-only` | `Species Fungorum record`, `fungal name` | CC BY 4.0 for the official Species Fungorum Plus GBIF dataset; verify release |
| [UNITE Community](https://unite.ut.ee/) | download | varies | `download-only` | `UNITE Species Hypothesis DOI`, `SH code`, `INSDC accession` | Database CC BY-SA 4.0; website text CC BY-SA 3.0; verify exact release attribution |
| [Westerdijk Fungal Biodiversity Institute Collections](https://wi.knaw.nl/Collection) | web | varies | `registry-only` | `CBS strain number`, `collection accession` | [unverified] Catalog, strain data, ordering, and material-transfer terms differ |
| [Wikidata](https://www.wikidata.org/) | api | none | `registry-only` | `Wikidata QID`, `external-ID property`, `taxon name` | Wikidata structured data is CC0; references and linked media retain their own rights |

### Traits

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [FunFun / traitecoevo fungaltraits](https://github.com/traitecoevo/fungaltraits) | download | none | `download-only` | `taxon name`, `Zenodo release DOI` | [unverified] Verify each versioned data release and its Zenodo metadata |
| [FungalTraits](https://doi.org/10.1186/s13225-020-00466-2) | download | none | `download-only` | `taxon name`, `source citation`, `trait record` | [unverified] Verify data-release license and cite the associated versioned Zenodo release |
| [FUNGuild](https://github.com/UMNFuN/FUNGuild) | download | none | `registry-only` | `taxon name`, `guild`, `trophic mode` | No LICENSE file was found in the official repository at review; obtain permission before redistribution |
| [GlobalFungi](https://globalfungi.com/) | api | none | `registry-only` | `sequence variant`, `sample ID`, `study ID`, `UNITE SH` | [unverified] Verify current GlobalFungi release terms; third-party mirrors may assert different terms |

### Transcriptomics

| Source | Access | Auth | Connector | Identifiers | License / rights |
|---|---|---|---|---|---|
| [Expression Atlas](https://www.ebi.ac.uk/gxa/home) | mixed | none | `registry-only` | `E-MTAB/E-GEOD accession`, `gene ID` | [unverified] Verify Expression Atlas and source-study reuse terms |
| [NCBI Gene Expression Omnibus](https://www.ncbi.nlm.nih.gov/geo/) | mixed | none | `registry-only` | `GSE`, `GSM`, `GPL`, `SRA accession` | [unverified] Review GEO data-use and submitter-specific terms |

## Full review notes

The canonical `registry/sources.yaml` contains each source's scope, official documentation,
identifiers, access constraints, rights status, and review notes without duplicating them here.
