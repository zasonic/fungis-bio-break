# Self-Hosted Biological & Medical AI Model Registry

`registry/models.yaml` pins **32 open-weight / self-hostable Hugging Face repositories** (`20` biological/chemical foundation models + `12` clinical/medical research models) to live-verified 40-character Git commit SHAs.

## Operating Principles

1. **Zero Proprietary API Dependency:** `validate_self_hosted_endpoint()` in `src/fungis_bio_break/pharma/ai_runtime.py` rejects `api.openai.com`, `chatgpt.com`, `api.anthropic.com`, and proprietary cloud hosts.
2. **Permissive Default Operating Profile:** By default (`permissive_only=True`), only OSI-permissive (`Apache-2.0`, `MIT`, `BSD`) models are activated. Custom-license or gated checkpoints (`ncbi/MedCPT-*` tagged `other` on HF, and `google/medgemma-2-*` / `embeddinggemma-biomed` gated under Health AI Developer Foundations Terms) are strictly optional.
3. **Hardware-Aware Sequential Execution:** `probe_hardware()` inspects vCPUs, available RAM, swap, disk, and CUDA/ROCm VRAM. `SequentialModelManager` unloads active weights and runs `gc.collect()` before loading the next model, raising `MemoryError` before an unquantized `30B+` checkpoint can exhaust host RAM.
4. **Pretraining Memorization Guard:** Every medical model records `knowledge_cutoff`. Whenever `prediction_cutoff < knowledge_cutoff`, `RuntimeTelemetry.memorization_risk` and `TemporalLeakageFinding` flag the run so historical backtests never mistake weight memorization for genuine prospective skill.

## Verified Medical AI Models (`v0.6.0`, Verified 2026-12-27)

| Registry ID | Hugging Face Repo | Pinned 40-char Commit SHA | Scale & Architecture | License | Commercial-Safe | Tier & Min RAM | Pretrain Cutoff |
|---|---|---|---|---|---|---|---|
| `pico-extractor` | `BiomedicalEvidencePlatform/pico-extractor` | `a5a5a1c56aae8a91c9cc58c2620df791887b7114` | `107.6M` `BertForTokenClassification` | `Apache-2.0` | **Yes** | `cpu_encoder` (`1 GiB`) | `2026-10` |
| `deberta-clinicaltrials-nli` | `OpenMed/DeBERTa-v3-ClinicalTrials-NLI-Large-v1` | `c7457c8539cf24f55550f4eafb368b6c319c0643` | `435.1M` `DebertaV2ForSequenceClassification` | `Apache-2.0` | **Yes** | `cpu_encoder` (`2.5 GiB`) | `2026-10` |
| `biomedbert-abstract-fulltext` | `microsoft/BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext` | `e1354b7a3a09615f6aba48dfad4b7a613eef7062` | `110M` `BertForMaskedLM` | `MIT` | **Yes** | `cpu_encoder` (`1 GiB`) | `2022-03` |
| `medcpt-query-encoder` | `ncbi/MedCPT-Query-Encoder` | `d83a36cc6b8e3a5c5e9d9d6ba156808c1643dcbc` | `109.5M` `BertModel` | NLM Custom (`other`) | No | `cpu_encoder` (`1 GiB`) | `2023-10` |
| `medcpt-article-encoder` | `ncbi/MedCPT-Article-Encoder` | `d05a736da4bb84ee4057b7f7999485be6ed85465` | `109.5M` `BertModel` | NLM Custom (`other`) | No | `cpu_encoder` (`1 GiB`) | `2023-10` |
| `medcpt-cross-encoder` | `ncbi/MedCPT-Cross-Encoder` | `71caf65d4927987813984f54c284405a13fcca49` | `109.5M` `BertForSequenceClassification` | NLM Custom (`other`) | No | `cpu_encoder` (`1 GiB`) | `2023-11` |
| `biogravity-inst` | `aigensciences/BioGravity-Inst` | `d78dd27b7534cfc217db1d19570b735f67ecd5e9` | `29.6B` `GravityMoEForCausalLM` | `Apache-2.0` | **Yes** | `local_quantized_or_gpu` (`20 GiB` Q4) | `2026-09` |
| `medresearcher-r1-32b` | `AQ-MedAI/MedResearcher-R1-32B` | `5477e47d58787a29d3c80207a2eccb055cc795b4` | `32.8B` `Qwen2ForCausalLM` | `MIT` | **Yes** | `local_quantized_or_gpu` (`22 GiB` Q4) | `2025-08` |
| `clinseek-35b-a3b` | `UCSC-VLAA/ClinSeek-35B-A3B` | `5361c48158ea9d609a41be423d46c9bd0d9b7109` | `35.1B / 3B active` `Qwen3_5Moe` | `Apache-2.0` | **Yes** | `local_quantized_or_gpu` (`22 GiB` Q4) | `2026-05` |
| `medgemma-2-26b-a4b-it` | `google/medgemma-2-26B-A4B-it` | `7b3cfd24a9016d61812993108993b225c840f38e` | `25.8B / 4B active` `Gemma4` | HAI-DEF Gated | No | `optional_gated_custom` (`18 GiB`) | `2026-12` |
| `medgemma-2-e4b-it` | `google/medgemma-2-E4B-it` | `394ee9f08c07a240872abc64a7b63e0bb8cbc13b` | `8.0B` `Gemma4` | HAI-DEF Gated | No | `optional_gated_custom` (`6 GiB`) | `2026-12` |
| `embeddinggemma-biomed` | `google/embeddinggemma-biomed` | `a25d1dc4e8aa30d1c18f0dec5562e8fdeb08ef56` | `744.4M` `EmbeddingGemma2` | HAI-DEF Gated | No | `optional_gated_custom` (`3 GiB`) | `2026-11` |

## Local Inference & Model Replacement Commands

```bash
# Inspect local hardware & permissive medical AI models
fbb pharma hardware

# Verify live Hugging Face LFS SHA-256 weight digests without downloading gigabytes of weights
fbb models inspect deberta-clinicaltrials-nli --commercial-safe
fbb models inspect clinseek-35b-a3b --commercial-safe

# Connect a self-hosted vLLM or llama.cpp loopback server (OpenAI cloud hosts are blocked)
python -c '
from fungis_bio_break.pharma.ai_runtime import SequentialModelManager
mgr = SequentialModelManager(local_server_url="http://127.0.0.1:8000")
print(mgr.hardware)
'
```
