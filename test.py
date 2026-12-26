from ss14tts import model, cis_model, speakers, cis_speakers, add_echo, add_radio_effect, add_robot
import io
import soundfile as sf

example_text = "В н+едрах т+ундры в+ыдры в г+етрах т+ырят в в+ёдра +ядра к+едров."
audio = model.apply_tts(text=example_text, speaker="random", sample_rate=24000, put_accent=False, put_yo=False)
buffer_ = io.BytesIO()
sf.write(buffer_, audio, 24000, format="ogg", subtype="VORBIS")
buffer_.seek(0)
buffer_ = add_echo(buffer_, output_format="ogg")
buffer_ = add_radio_effect(buffer_, 24000, format="ogg")
buffer_ = add_robot(buffer_, 24000, format="ogg")

cis_audio = cis_model.apply_tts(text=example_text, speaker=cis_speakers[0], sample_rate=24000, put_accent=False, put_yo=False)
cis_buffer = io.BytesIO()
sf.write(cis_buffer, cis_audio, 24000, format="ogg", subtype="VORBIS")
