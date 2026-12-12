"""Mixingの起動設定。変更後はRemote MIDI Scriptを再読み込みする。

device / send / occurrence は1始まり。deviceは選択トラック直下の順番。
parameterはLiveが公開する名前との完全一致。Noneまたは未指定は未割り当て。
Instrumentの配置は従来どおりcustom_parameter_order.pyで設定する。
"""

# "configured": 下記の設定を使う新Mixing（標準）。"legacy": 従来の固定Mixing。
MIXING_IMPLEMENTATION = "configured"

# 各列は上段・中段・下段のエンコーダー、フェーダーの順。
MIXING_ASSIGNMENTS = {
    # Column1
    "encoder_1": None,
    "encoder_9": None,
    "encoder_17": None,
    "fader_1": None,

    # Column2
    "encoder_2": {"device": 5, "parameter": "Balance"},
    "encoder_10": {"device": 5, "parameter": "Width"},
    "encoder_18": {"device": 5, "parameter": "HPF"},
    "fader_2": {"device": 5, "parameter": "Volume"},

    # Column3 - Saturator
    "encoder_3": {"device": 6, "parameter": "Device On"},
    "encoder_11": {"device": 6, "parameter": "Type"},
    "encoder_19": {"device": 6, "parameter": "Dry/Wet", "auto_bypass": {"off_at": "min"}},
    "fader_3": {"device": 6, "parameter": "Drive", "min": 0.5, "max": 5 / 6},

    # Column4 - EQ Eight
    "encoder_4": {"device": 7, "parameter": "3 Filter Type A"},
    "encoder_12": {"device": 7, "parameter": "3 Frequency A"},
    "encoder_20": {"device": 7, "parameter": "3 Q A"},
    "fader_4": {"device": 7, "parameter": "3 Gain A"},

    # Column5 - Compressor
    "encoder_5": {"device": 8, "parameter": "Ratio"},
    "encoder_13": {"device": 8, "parameter": "Attack"},
    "encoder_21": {"device": 8, "parameter": "Release"},
    "fader_5": {"device": 8, "parameter": "Threshold", "auto_bypass": {"off_at": "max"}},

    # Column6 - Echo
    "encoder_6": {"device": 10, "parameter": "L Synced"},
    "encoder_14": {"device": 10, "parameter": "L Sync Mode"},
    "encoder_22": {"device": 10, "parameter": "Feedback"},
    "fader_6": {"device": 10, "parameter": "Dry Wet", "auto_bypass": {"off_at": "min"}},

    # Column7 - Reverb
    "encoder_7": {"device": 11, "parameter": "Predelay"},
    "encoder_15": {"device": 11, "parameter": "Room Size"},
    "encoder_23": {"device": 11, "parameter": "Decay Time"},
    "fader_7": {"device": 11, "parameter": "Dry/Wet", "auto_bypass": {"off_at": "min"}},

    # Column8 - Mixer
    "encoder_8": {"mixer": "cue_volume"},
    "encoder_16": {"mixer": "pan"},
    "encoder_24": {"device": 12, "parameter": "Gain"},
    "fader_8": {"mixer": "volume"},
}

# 記入例：使う枠のNoneを下記のような辞書に置き換える。
# "encoder_1": {"device": 4, "parameter": "Device On", "directional_on_off": True},
# "encoder_8": {"mixer": "cue_volume"},  # Masterのブラウザ・プレビュー音量
# "encoder_9": {"device": 4, "parameter": "Attack"},
# "encoder_10": {"device": 5, "parameter": "Gain", "occurrence": 2},
# "encoder_16": {"mixer": "send", "send": 1},
# "encoder_24": {"mixer": "pan"},
# "fader_8": {"mixer": "volume"},
# directional_on_off=Trueは左回しで最小値、右回しで最大値。エンコーダー専用。
# 省略またはFalseなら通常操作。Device Onもフェーダーへ通常割り当て可能。
# auto_bypassは操作時だけ同じデバイスのDevice Onを連動させる。
# off_at="min"なら最小値でOFF、off_at="max"なら最大値でOFF。それ以外はON。
# "fader_6": {"device": 10, "parameter": "Dry/Wet", "auto_bypass": {"off_at": "min"}},
# "fader_5": {"device": 8, "parameter": "Threshold", "auto_bypass": {"off_at": "max"}},
