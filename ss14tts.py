import base64, os, io, re, sys

from ruaccent import RUAccent

from src.SpeakerPatch import SpeakerPatch,SpeakerPatchInit,GetAllSpeakers
from src.WarmUp import WarmUp
from src.SoundEffects import add_echo, add_radio_effect, add_robot
from src.Normalize import normalize_loudness
from src.Ss14Ngrams import SS14_CUSTOM_DICT, SS14_CUSTOM_NGRAMS

import torch

import soundfile as sf

# ffmpeg fix
current_directory = os.path.abspath(os.path.dirname(__file__))
bin_directory = os.path.join(current_directory, 'bin')
os.environ['PATH'] = f"{bin_directory}:{os.environ['PATH']}"
sys.path.append(bin_directory)

_RUACCENT_LOCAL = os.path.join(os.getcwd(), "ruaccent--accentuator-v2", "main")
accent = RUAccent()
accent.load(
    model=os.environ.get("RUACCENT_MODEL", "small"),
    threads=int(os.environ.get("threads", "6")),
    workdir=_RUACCENT_LOCAL if os.path.isdir(os.path.join(_RUACCENT_LOCAL, "homograph_small")) else os.getcwd(),
    custom_dict=SS14_CUSTOM_DICT,
    custom_ngrams=SS14_CUSTOM_NGRAMS,
)

#print(torchaudio.list_audio_backends())

torch.set_num_threads(int(os.environ.get("threads","6")))
#torchaudio.set_audio_backend("sox")

deviceName = "cuda" if torch.cuda.is_available() else "cpu"
device = torch.device(deviceName)

ApiToken = os.environ.get("apitoken","test")

local_file = 'model.pt'
if not os.path.isfile(local_file):
    print("Start download silero models")
    torch.hub.download_url_to_file('https://models.silero.ai/models/tts/ru/v3_1_ru.pt',
                                   local_file)  

model = torch.package.PackageImporter(local_file).load_pickle("tts_models", "model")
example_text = "В недрах тундры выдры в г+етрах т+ырят в вёдра ядра кедров."

model.to(device)  # gpu or cpu

cis_file = 'model_cis.pt'
if not os.path.isfile(cis_file):
    print("Start download silero cis models")
    torch.hub.download_url_to_file('https://models.silero.ai/models/tts/ru/v5_cis_base.pt',
                                   cis_file)

cis_model = torch.package.PackageImporter(cis_file).load_pickle("tts_models", "model")
cis_model.to(device)

from flask import Flask, request, jsonify, abort, send_file, send_from_directory

app = Flask(__name__, static_folder='www')

#import logging
#log = logging.getLogger('werkzeug')
#log.setLevel(logging.ERROR)
#app.logger.disabled = True
#log.disabled = True


# доступные спикера
speakers = model.speakers # ['aidar', 'baya', 'kseniya', 'xenia', 'eugene', 'random']
cis_speakers = sorted([speaker for speaker in cis_model.speakers if speaker.startswith('ru_')])

SpeakerPatchInit(model,example_text)

@app.route('/')
def index():
    return send_from_directory('www', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('www', path)

@app.route('/voices')
def api_voices():
    voices = GetAllSpeakers(speakers, cis_speakers)
    return jsonify(voices)

# Docker HealthCheck
@app.route('/health', methods=['GET'])
def doHEALTH():
    return "OK"

# TTS вход
@app.route('/tts', methods=['POST'])
def doTTS():
    req = request.json
    if 'api_token' not in req:
        abort(400, description="Missing api_token")
        return
    if req['api_token'] != ApiToken:
        abort(403)
        return
    if 'text' not in req:
        abort(400, description="Missing text")
        return
    if 'speaker' not in req:
        abort(400, description="Missing speaker")
        return
    audio = None
    speaker = req['speaker']

    if 'sample_rate' not in req:
        req['sample_rate'] = 24000
    if 'put_accent' not in req:
        req['put_accent'] = True
    if 'put_yo' not in req:
        req['put_yo'] = False
    if 'format' not in req:
        req['format'] = 'ogg'

    speaker, voiceFile = SpeakerPatch(speaker, speakers, cis_speakers)
    tts_model = cis_model if speaker in cis_speakers else model
    if 'ssml' in req and req['ssml']:
        text, accented = patch_ssml(req['text'])
    else:
        text, accented = patch_text(req['text'])
    # ruaccent уже поставил ударения и ё. Новая Silero при put_accent=True
    # перечитывает текст и стирает разметку: "м+ед" снова звучит как "мёд".
    tts_kwargs = {
        'speaker': speaker,
        'sample_rate': req['sample_rate'],
        'put_accent': False if accented else req['put_accent'],
        'put_yo': False if accented else req['put_yo'],
    }
    if tts_model is model:
        tts_kwargs['voice_path'] = voiceFile

    if 'ssml' in req and req['ssml']:
        audio = tts_model.apply_tts(ssml_text=text, **tts_kwargs)
    else:
        audio = tts_model.apply_tts(text=text, **tts_kwargs)
    audio = normalize_loudness(audio)
    # Saving to bytes buffer
    with io.BytesIO() as buffer_:
        if req["format"] == "ogg":
            sf.write(buffer_, audio, req['sample_rate'], format="ogg", subtype="VORBIS")
        else:
            sf.write(buffer_, audio, req['sample_rate'], format=req["format"])
        #torchaudio.save(buffer_, audio.unsqueeze(0), req['sample_rate'], format=req["format"])
        buffer_.seek(0)

        effect = None
        if 'effect' in req:
            effect = req['effect']

        if effect == "Echo": 
            buffer_ = add_echo(buffer_, output_format=req["format"])
        elif effect == "Radio":
            buffer_ = add_radio_effect(buffer_, req['sample_rate'], format=req["format"])
        elif effect == "Robot":
            buffer_ = add_robot(buffer_, req['sample_rate'], format=req["format"])

        return jsonify({'results': [{'audio': base64.b64encode(buffer_.getvalue()).decode()}]})

# Silero отводит однобуквенному слову одно окно 12.5 мс. У "в" этого мало:
# перед согласной предлог пропадает. Пауза и prosody длительность не увеличивают,
# а "вв" модель уже тянет как обычный короткий слог.
_STANDALONE_V = re.compile(r"(?<![А-Яа-яЁё])([Вв])(?![А-Яа-яЁё])")

def _lengthen_standalone_v(text):
    return _STANDALONE_V.sub(lambda match: match.group(1) + "в", text)

def patch_ssml(ssml_content):
    try:
        return _lengthen_standalone_v(accent.process_all(ssml_content, skip_regex=r"<[^>]+>")), True
    except:
        return ssml_content, False  # Если не удалось поставить ударение, возвращаем исходный текст

def patch_text(text_content):
    try:
        return _lengthen_standalone_v(accent.process_all(text_content)), True
    except:
        return text_content, False  # Если не удалось поставить ударение, возвращаем исходный текст

if __name__ == '__main__':
    WarmUp(model, speakers, cis_model, cis_speakers)
    app.run(host= '0.0.0.0',debug=False,port=int(os.environ.get("PORT","5000")))
