import torch
import torch.nn.functional as F

# Медиана текущих Silero v3 на типичной фразе: RMS около 0.15 (−16.5 dB).
TARGET_RMS = 0.15
# Запас под перерегу Vorbis: после ogg пик остаётся ниже −0.4 dB.
PEAK_LIMIT = 0.80
SILENCE_RMS = 1e-4
VOICED_THRESHOLD = 0.02
LIMITER_WINDOW = 128


def _rms(wav):
    return torch.sqrt(torch.mean(wav * wav))


def _lookahead_limit(wav, limit=PEAK_LIMIT, window=LIMITER_WINDOW):
    if wav.numel() == 0:
        return wav

    kernel = window * 2 + 1
    envelope = F.max_pool1d(
        wav.abs().view(1, 1, -1),
        kernel_size=kernel,
        stride=1,
        padding=window,
    ).view(-1)
    if envelope.numel() != wav.numel():
        envelope = envelope[: wav.numel()]

    gain = torch.ones_like(wav)
    over = envelope > limit
    gain[over] = limit / envelope[over]
    smooth = F.avg_pool1d(
        gain.view(1, 1, -1),
        kernel_size=kernel,
        stride=1,
        padding=window,
    ).view(-1)
    if smooth.numel() != wav.numel():
        smooth = smooth[: wav.numel()]

    instant = torch.ones_like(wav)
    loud = wav.abs() > limit
    instant[loud] = limit / wav.abs()[loud]
    return wav * torch.minimum(smooth, instant)


def normalize_loudness(audio, target_rms=TARGET_RMS, peak_limit=PEAK_LIMIT):
    if audio is None:
        return audio

    wav = audio.detach().float().reshape(-1)
    if wav.numel() == 0:
        return audio

    voiced = wav[wav.abs() > VOICED_THRESHOLD]
    measure = voiced if voiced.numel() > 0 else wav
    if float(_rms(measure)) < SILENCE_RMS:
        return audio

    full_rms = _rms(wav)
    if float(full_rms) < SILENCE_RMS:
        return audio

    wav = wav * (target_rms / full_rms)
    wav = _lookahead_limit(wav, limit=peak_limit)

    limited_rms = _rms(wav)
    if float(limited_rms) >= SILENCE_RMS and float(limited_rms) < target_rms:
        wav = wav * (target_rms / limited_rms)
        wav = _lookahead_limit(wav, limit=peak_limit)

    peak = torch.max(wav.abs())
    if float(peak) > peak_limit:
        wav = wav * (peak_limit / peak)

    return wav.reshape(audio.shape).to(dtype=audio.dtype, device=audio.device)
