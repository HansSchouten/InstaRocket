"""One offline worker per batch, launched with the separate Chatterbox interpreter."""

import json
import os
import sys
from contextlib import redirect_stdout
from time import perf_counter


def generate(request):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TQDM_DISABLE="1")
    import soundfile
    import torch

    torch.set_num_threads(request["threads"])
    torch.set_num_interop_threads(1)
    from chatterbox.tts import ChatterboxTTS

    tts = ChatterboxTTS.from_local(request["model"], device="cpu")
    if tts.conds is None:
        raise ValueError("Chatterbox mist de standaardstem in conds.pt.")
    times = []
    for text, path in request["jobs"]:
        start = perf_counter()
        samples = tts.generate(text)
        times.append(perf_counter() - start)
        soundfile.write(
            path, samples.detach().cpu().numpy().reshape(-1), tts.sr, subtype="PCM_16"
        )
    return times


if __name__ == "__main__":
    # Keep third-party progress messages out of the JSON result.
    with redirect_stdout(sys.stderr):
        seconds = generate(json.load(sys.stdin))
    print(json.dumps(seconds))
