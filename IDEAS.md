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

## Read lips from a webcam

**Why:** to dictate silently in public. Looked into in December 2026.

**What was found:**
- It can run offline, and quickly enough on a CPU. Auto-AVSR as an int8 ONNX model is about 200 MB.
- Roughly 40 to 60% of silently mouthed words come out wrong for a face it hasn't learned. A language model helps, but can invent fluent sentences that were never said.
- The best English models are tied to research-only training data, so they can't be shipped with this app, and could not be used if it were ever sold.

**How to test:**
1. Try whispering into the keypad first, with about 30 typical messages. The live pass may drop quiet words, because its speech filter is stricter than the final one's.
2. Only if that isn't enough, score about 50 mouthed messages with a script outside the app. Stop if more than 30% of the words are still wrong after tuning.
3. If it passes, start with a short personal phrase list, off by default.

**Watch out for:** never press Enter by itself after lip reading, keep video only in memory, and show clearly when the camera is on.
