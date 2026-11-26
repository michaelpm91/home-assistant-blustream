"""Constants for the Blustream integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "blustream"
MANUFACTURER = "Blustream"

SCAN_INTERVAL = timedelta(seconds=30)

# EDID slots by the number EDID xx DF zz takes and the Web-GUI reports.
# 37 is not a DF slot: the Web-GUI sends EDID xx CP for it.
EDID_COPY = 37
EDID_OPTIONS: dict[int, str] = {
    0: "1080p60, 2ch PCM",
    1: "1080p60, 5.1ch DTS/Dolby",
    2: "1080p60, 7.1ch DTS/Dolby/HD",
    3: "1080i60, 2ch PCM",
    4: "1080i60, 5.1ch DTS/Dolby",
    5: "1080i60, 7.1ch DTS/Dolby/HD",
    6: "1080p60 3D, 2ch PCM",
    7: "1080p60 3D, 5.1ch DTS/Dolby",
    8: "1080p60 3D, 7.1ch DTS/Dolby/HD",
    9: "4K30 4:4:4, 2ch PCM",
    10: "4K30 4:4:4, 5.1ch DTS/Dolby",
    11: "4K30 4:4:4, 7.1ch DTS/Dolby/HD",
    12: "4K60 4:2:0, 2ch PCM",
    13: "4K60 4:2:0, 5.1ch DTS/Dolby",
    14: "4K60 4:2:0, 7.1ch DTS/Dolby/HD",
    15: "4K60 4:4:4 8-bit, 2ch PCM",
    16: "4K60 4:4:4 8-bit, 5.1ch DTS/Dolby",
    17: "4K60 4:4:4 8-bit, 7.1ch DTS/Dolby/HD",
    18: "4K60 4:4:4 HDR 10-bit, 2ch PCM",
    19: "4K60 4:4:4 HDR 10-bit, 5.1ch DTS/Dolby",
    20: "4K60 4:4:4 HDR 10-bit, 7.1ch DTS/Dolby/HD",
    21: "4K60 4:4:4 HDR 12-bit, 2ch PCM",
    22: "4K60 4:4:4 HDR 12-bit, 5.1ch DTS/Dolby",
    23: "4K60 4:4:4 HDR 12-bit, 7.1ch DTS/Dolby/HD",
    24: "4K60 4:4:4 HDR 10-bit + DV, 2ch PCM",
    25: "4K60 4:4:4 HDR 10-bit + DV, 5.1ch DTS/Dolby",
    26: "4K60 4:4:4 HDR 10-bit + DV, 7.1ch DTS/Dolby/HD",
    27: "4K60 4:4:4 HDR 12-bit + DV, 2ch PCM",
    28: "4K60 4:4:4 HDR 12-bit + DV, 5.1ch DTS/Dolby",
    29: "4K60 4:4:4 HDR 12-bit + DV, 7.1ch DTS/Dolby/HD",
    30: "DVI 1280x1024@60, no audio",
    31: "DVI 1920x1080@60, no audio",
    32: "DVI 1920x1200@60, no audio",
    33: "1920x1200@60, 2ch/6ch PCM",
    34: "User EDID 1",
    35: "User EDID 2",
    36: "Pass-through from display",
    EDID_COPY: "Copy from display",
}
