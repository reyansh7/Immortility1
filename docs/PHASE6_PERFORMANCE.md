# Phase 6 performance

Windows 11, RTX 4060 Laptop 8 GB (driver 621.47), 16 GB RAM, portable Ollama 0.40.22, `immortility-qwen3.5-4b` Q4_K_M, 4096
context. One GPU campaign at a time.

| Per arm (56 attempts); ranges are the two arms | Campaign 1 | Revision |
|---|---|---|
| Work, request to terminal state: median / p95 | 6.73 / 7.65-7.70 s | 6.1-6.2 / 7.5-7.6 s |
| Setup, cold gateway start: median / p95 | 8.7 / 9.7 s | 8.6 / 8.7 s |
| Model calls per arm | 92 | 93-94 |
| Prompt / completion tokens per arm | about 119,800 / 5,100-5,300 | about 121,600-123,200 / 5,300-5,400 |
| Calls with unknown usage | 0 | 1 per arm (a cancel attempt whose usage was not recorded) |

A verified answer costs about 9 s of setup plus 6 s of work. The setup is the isolated single-task gateway: each read starts
Hermes afresh. Extraction adds no model call over the native answer.

| Resources across all Phase 6 launches | |
|---|---|
| Peak GPU memory | 3765 MiB of 8188 |
| Lowest free RAM seen | about 3.0 GiB (pause threshold 1 GiB) |
| Warm decode rate | about 64 tokens/s |

| Budget | Used | Cap |
|---|---|---|
| Model calls, all kinds | 432 (live 371, pilot 24, engineering 30, warm-up 7) | 512 |
| Model work | 1,512 s | 7,200 s |
| Engineering calls | 30 | 32 |
| Warm-ups | 7 | 8 |

Codex consumed none of this budget before the handover.
