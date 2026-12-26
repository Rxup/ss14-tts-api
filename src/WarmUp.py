from datetime import datetime

example_text = "В н+едрах т+ундры в+ыдры в г+етрах т+ырят в в+ёдра +ядра к+едров."

def _warm_speaker(model, speaker):
    print("speaker: "+speaker)
    start_time = datetime.now()
    model.apply_tts(text=example_text, speaker=speaker, sample_rate=24000, put_accent=False, put_yo=False)
    end_time = datetime.now()
    print('speaker: {} done: {}'.format(speaker,end_time - start_time))

# WarmUp
def WarmUp(model, speakers, cis_model=None, cis_speakers=None):
    print("WarmUp!")
    for speaker in speakers:
        if speaker == 'random':
            continue
        _warm_speaker(model, speaker)
    if cis_model is None or not cis_speakers:
        return
    print("WarmUp CIS!")
    for speaker in cis_speakers:
        _warm_speaker(cis_model, speaker)