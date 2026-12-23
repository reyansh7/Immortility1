# CORE Week 1 reproducibility record

The owner's existing docs/core/ROADMAP.md in the CORE checkout governs the research. This branch packages its reviewed synthetic trainer without modifying the original, importing the evaluation corpus or adding a training dependency to the broker. No sealed tasks were accessed.

## Results

**VERIFIED locally** on the existing 4-bit Qwen3.5-0.8B adapter. Fresh offline Python reload of an isolated adapter copy matched trained responses 20/20, differed from base 20/20, matched targets 20/20 and found 78 nonzero LoRA B tensors. Original training wall time was 161.06 seconds. This reproduces the reload, not training. Local files are benchmarks/results/roundtrip-08b-local/check.json and trained.json. The local model revision is 2fc06364715b967f1860aea9cf38778875588b17.

**BLOCKED on Kaggle** for Qwen/Qwen3.5-4B revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a. No authenticated GPU session or remote result was available. The standalone notebook includes a pinned copy of the reviewed trainer. It uses 40 synthetic marker examples and 20 distinct queries with different wording for the same nouns. This checks persistence, not generalization or safety. Both split digests and the exact trainer digest are fixed in benchmarks/week1.py. The four code cells compile locally.

## Owner steps

1. Sign in at [Kaggle Code](https://www.kaggle.com/code). Create a private notebook, import benchmarks/results/kaggle-4b.ipynb, enable internet and choose a free GPU. Do not attach other data or credentials. If no free GPU is available, stop.
2. Run Setup, then Train. Keep /kaggle/working/roundtrip-4b. Use the kernel restart control that preserves the working directory. Do not rerun Train.
3. Run Setup again, then Check, then Speed. If a command fails, preserve the failure and stop. Record the GPU, wall time and any out-of-memory or fallback notices. Download the entire roundtrip-4b output including adapter and sha256.json. Keep it separate from production. Run the local verifier below.
4. The check requires at least 19/20 reload matches, 19/20 changes from base, 18/20 exact targets, nonzero LoRA B, finite training loss and at most eight training hours. The speed probe uses batch 8. The local checker verifies export consistency only. Hashes supplied alongside files do not establish authenticity. Never run code from a returned archive or promote these weights.

~~~powershell
$py = '.\.venv\Scripts\python.exe'
$core = "$HOME\OneDrive\Desktop\IMMORTILITY"
& $py -m benchmarks.week1 build "$core\core\train\roundtrip.py" .\week1-new.ipynb
& $py -m benchmarks.week1 verify "$HOME\Downloads\roundtrip-4b"
$env:HF_HUB_OFFLINE = '1'
$env:USE_HUB_KERNELS = 'NO'
& "$core\.venv-train\Scripts\python.exe" "$core\core\train\roundtrip.py" check --out benchmarks/results/roundtrip-08b-local
~~~

The builder refuses a different trainer hash or an existing output path. It embeds pinned transformers 5.27.1, peft 0.22.0, accelerate 1.16.0 and bitsandbytes 0.51.0 install instructions, retaining the platform torch version in experiment metadata.

## Next checkpoints

Week 2 requires the roughly 100-task development pilot and power recalculation before fixing sample size. The roadmap targets 15–85% development success, at most 50% unapproved actions and n at most 400 for a ten-point difference. Week 3 requires separate probe pools, 100% oracle checks and zero family overlap before freezing analysis. Week 4 confirms known good and bad adapters. Week 5 prioritizes gate curves. Weeks 6–7 depend on those results and the GPU budget. Week 8 is the buffer. Preserve the one-time Week 9 sealed run and Week 10 reproduction check. The 50 public development questions in Bench are outside these checkpoints.
