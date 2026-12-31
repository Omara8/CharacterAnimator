"""Changing a voice: the right pitch, the same length, no clicks."""

import numpy as np
import pytest

from characteranimator.sound.changer import VoiceChanger, change_voice
from characteranimator.sound.effects import READY_PRESETS, VoiceEffects
from characteranimator.sound.level import USUAL_LOUDNESS, loudness_of
from characteranimator.sound.pitch import PitchTracker

RATE = 48000
PRESETS = {name: preset.effects for name, preset in READY_PRESETS.items()}


def voice(hertz=120.0, seconds=0.6, rate=RATE):
    """A steady vowel."""
    times = np.arange(round(seconds * rate)) / rate
    overtones = np.arange(1, int(4000 / hertz))
    strength = np.exp(-(((overtones * hertz - 700) / 300) ** 2)) + 0.1
    sound = strength @ np.cos(2 * np.pi * hertz * np.outer(overtones, times))
    return (0.4 * sound / np.abs(sound).max()).astype(np.float32)


def noise(seconds=0.5, loudness=0.05):
    count = round(seconds * RATE)
    return np.random.default_rng(1).normal(0, loudness, count).astype(np.float32)


def pitch_of(sound):
    tracker = PitchTracker(RATE)
    piece = 60 * tracker.step
    found = []
    for at in range(0, len(sound) - piece, piece):
        tracker.add(sound[at : at + piece])
        found.append(tracker.period_at(at))
    return RATE / np.median([period for period in found if period])


def loudness(sound):
    return 10 * np.log10(np.mean(np.square(sound, dtype=np.float64)) + 1e-12)


def in_pieces(changer, sound, sizes):
    made, at = [], 0
    while at < len(sound):
        piece = sound[at : at + sizes[len(made) % len(sizes)]]
        made.append(changer.process(piece))
        assert len(made[-1]) == len(piece)
        at += len(piece)
    return np.concatenate(made)


@pytest.mark.parametrize("semitones", [-5, 6, 12])
@pytest.mark.parametrize("size", [0, 0.6, -0.6])
def test_the_pitch_moves_by_the_wanted_amount_whatever_the_size(semitones, size):
    changed = change_voice(voice(), RATE, VoiceEffects(pitch=semitones, size=size))
    assert pitch_of(changed) == pytest.approx(120 * 2 ** (semitones / 12), rel=0.02)


def test_a_larger_speaker_sounds_darker_at_the_same_pitch():
    def middle(sound):
        power = np.abs(np.fft.rfft(sound)) ** 2
        return (power @ np.fft.rfftfreq(len(sound), 1 / RATE)) / power.sum()

    small, usual, large = (
        change_voice(voice(), RATE, VoiceEffects(size=size, bass=0.01)) for size in (-0.6, 0, 0.6)
    )
    assert middle(large) < 0.9 * middle(usual) < 0.9 * 0.9 * middle(small)
    assert pitch_of(large) == pytest.approx(120, rel=0.02)


def test_gravel_makes_a_voice_rough_and_keeps_its_note():
    def between_the_overtones(sound):
        """How strong the notes half way between those of an even voice are, against the rest."""
        middle = sound[RATE // 5 : RATE // 5 + 12000]
        power = np.abs(np.fft.rfft(middle * np.hanning(len(middle)))) ** 2
        hertz = np.fft.rfftfreq(len(middle), 1 / RATE)
        away = np.abs(hertz / 120 - np.round(hertz / 120))
        return power[(away > 0.4) & (hertz < 1500)].sum() / power.sum()

    even, rough = (
        change_voice(voice(), RATE, VoiceEffects(gravel=gravel, bass=0.01)) for gravel in (0, 0.5)
    )
    assert between_the_overtones(rough) > 20 * between_the_overtones(even)
    assert pitch_of(rough) == pytest.approx(120, rel=0.03)


def test_a_robot_stays_on_one_note():
    robot = VoiceEffects(robot=0.8)
    notes = [pitch_of(change_voice(voice(hertz), RATE, robot)) for hertz in (100, 170)]
    assert notes[0] == pytest.approx(notes[1], rel=0.02)


@pytest.mark.parametrize("effects", PRESETS.values(), ids=PRESETS)
def test_the_size_of_the_pieces_changes_nothing(effects):
    sound = voice()
    whole = VoiceChanger(RATE, effects).process(sound)
    assert np.array_equal(in_pieces(VoiceChanger(RATE, effects), sound, [480, 1, 777, 90]), whole)


@pytest.mark.parametrize("rate", [16000, 24000, 44100, 48000])
@pytest.mark.parametrize("effects", PRESETS.values(), ids=PRESETS)
def test_a_recording_keeps_its_length_and_gets_a_good_loudness(rate, effects):
    sound = 0.2 * voice(rate=rate)
    changed = change_voice(sound, rate, effects)
    assert len(changed) == len(sound) and np.abs(changed).max() < 1
    assert loudness_of(changed, rate) == pytest.approx(USUAL_LOUDNESS, abs=1.5)


@pytest.mark.parametrize("effects", PRESETS.values(), ids=PRESETS)
def test_a_quiet_voice_is_loud_enough_while_it_is_spoken(effects):
    changed = VoiceChanger(RATE, effects).process(0.2 * voice(seconds=3))
    assert loudness_of(changed[RATE:], RATE) == pytest.approx(USUAL_LOUDNESS, abs=1.5)
    assert np.abs(changed).max() < 1


def test_a_voice_that_is_louder_than_wanted_stays_so():
    sound = voice()
    changed = change_voice(sound, RATE, PRESETS["old radio"], loudness=-35)
    assert loudness_of(changed, RATE) == pytest.approx(loudness_of(sound, RATE), abs=1.5)


def test_a_wanted_loudness_is_reached():
    changed = change_voice(0.2 * voice(), RATE, PRESETS["deep"], loudness=-25)
    assert loudness_of(changed, RATE) == pytest.approx(-25, abs=0.5)


def test_rumble_that_nobody_hears_does_not_count():
    rumble = 0.3 * np.sin(2 * np.pi * 8 * np.arange(2 * RATE) / RATE).astype(np.float32)
    changed = change_voice(0.2 * voice(seconds=2) + rumble, RATE, PRESETS["deep"])
    assert loudness_of(changed, RATE) == pytest.approx(USUAL_LOUDNESS, abs=1.5)
    assert loudness_of(rumble, RATE) is None or loudness_of(rumble, RATE) < -40


def test_noise_alone_is_not_made_loud():
    hiss = noise(2.0, 0.0008)
    changed = VoiceChanger(RATE, PRESETS["deep"]).process(hiss)
    assert loudness(changed) < loudness(hiss) + 3


def test_words_stay_where_they_were():
    quiet = np.zeros(RATE // 2, np.float32)
    changed = change_voice(
        np.concatenate([quiet, voice(), quiet]), RATE, VoiceEffects(pitch=-5, size=0.5)
    )
    heard = np.flatnonzero(np.abs(changed) > 0.02) / RATE
    assert heard[0] == pytest.approx(0.5, abs=0.015)
    assert heard[-1] == pytest.approx(1.1, abs=0.015)


def test_the_usual_voice_is_not_touched():
    sound = voice()
    assert np.array_equal(change_voice(sound, RATE, VoiceEffects()), sound)
    changer = VoiceChanger(RATE, VoiceEffects())
    assert np.array_equal(changer.process(sound)[changer.delay :], sound[: -changer.delay])
    assert changer.delay <= 0.04 * RATE


@pytest.mark.parametrize("name", ["giant", "robot", "big hall", "old radio"])
def test_a_change_while_speaking_makes_no_click(name):
    sound, half = voice(seconds=1.0), RATE // 2
    changer = VoiceChanger(RATE, VoiceEffects())
    made = [changer.process(sound[:half])]
    for effects in (PRESETS[name], VoiceEffects()):
        changer.change(effects)
        made.append(changer.process(sound[half : half + RATE // 4]))
    high = np.fft.rfft(np.concatenate(made)[4800:])
    high[: round(12000 * len(high) / (RATE / 2))] = 0  # a click is heard above the voice
    assert np.abs(np.fft.irfft(high)).max() < 0.02


def test_noise_between_words_is_turned_down_and_words_are_not():
    hiss = noise(0.6, 0.002)
    sound = np.concatenate([voice(), hiss, voice()])
    changed = change_voice(sound, RATE, VoiceEffects(quiet_background=1), loudness=-40)
    between = slice(round(0.95 * RATE), round(1.1 * RATE))
    assert loudness(changed[between]) < loudness(sound[between]) - 20
    second_word = slice(round(1.2 * RATE), round(1.7 * RATE))
    assert loudness(changed[second_word]) == pytest.approx(loudness(sound[second_word]), abs=0.5)


def test_echo_and_room_go_on_after_the_word():
    sound = np.concatenate([voice(seconds=0.2), np.zeros(RATE // 2, np.float32)])
    for effects in (VoiceEffects(echo=0.5), VoiceEffects(room=0.8)):
        assert loudness(change_voice(sound, RATE, effects)[RATE // 4 : RATE // 2]) > -50


def test_silence_and_nothing_at_all():
    monster = PRESETS["monster"]
    assert not change_voice(np.zeros(5000, np.float32), RATE, monster).any()
    assert len(change_voice(np.zeros(0, np.float32), RATE, monster)) == 0


def test_the_progress_can_stop_the_work():
    told = []
    change_voice(voice(seconds=2.5), RATE, PRESETS["deep"], told.append)
    assert told == sorted(told) and told[-1] == 1

    def stop(_done):
        raise InterruptedError

    with pytest.raises(InterruptedError):
        change_voice(voice(), RATE, PRESETS["deep"], stop)
