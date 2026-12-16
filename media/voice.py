import csv
import wave
from pathlib import Path
from piper_tts import PiperVoice, SynthesisConfig

voice = PiperVoice.load("denis.onnx")
for i, (*_, text) in enumerate(
    csv.reader(open("../../media/story.tsv"), delimiter="\t")
):
    with wave.open(str(Path(f"voice{i:02}.wav")), "wb") as w:
        voice.synthesize_wav(
            text.replace("прокторинг", "про́кторинг"),
            w,
            syn_config=SynthesisConfig(
                length_scale=1.0,
                noise_scale=0.4,
                noise_w_scale=0.3,
                sentence_silence=0.15,
            ),
        )
    with wave.open(f"voice{i:02}.wav") as w:
        print(i, round(w.getnframes() / w.getframerate(), 2), flush=True)
