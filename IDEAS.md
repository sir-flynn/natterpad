# Shelved ideas

Things worth trying later. Nothing here is planned or promised.

## Compare NVIDIA Parakeet with Whisper

**Why:** published English tests suggest Parakeet TDT 0.6B is more accurate than the current Whisper `large-v3-turbo`, and much faster. That could make both the live words and the final correction quicker. Figures vary between sources, so it needs testing on real dictation.

**How to test:**
1. Record about 10 short sentences on the AU05, with names, fillers and pauses. Keep the recordings out of the repo, and delete them afterwards.
2. Run both models on them, and compare word errors, time per phrase and GPU memory.
3. Check that Parakeet gives word timings, because commas and full stops are worked out from pauses.

**Watch out for:** the pause, laugh and filler handling is tuned to Whisper and would need retuning.

**Starting points:** [the model](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2), and [onnx-asr](https://pypi.org/project/onnx-asr/), which runs it without NeMo or PyTorch. Qwen3-ASR 1.7B and NVIDIA Nemotron Streaming 0.6B are other candidates.
