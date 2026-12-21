"""Offline installation and repair smoke test. No recordings required."""
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
import repair as r

for exe in (r.BUZZ, r.FFMPEG):
    if not exe.is_file():
        raise SystemExit(f"Missing {exe}")
subprocess.run([str(r.FFMPEG), "-version"], check=True, stdout=subprocess.DEVNULL)
model = r.DB.parent / "Cache/models/whisper/large-v3.pt"
if not model.is_file():
    print("Model absent from default cache. Run a short Whisper large-v3 job in Buzz first.")
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    audio = root / "test file.wav"
    subprocess.run([str(r.FFMPEG), "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc", "-t", "4", str(audio)], check=True)
    cues = [r.Cue(0, 1000, "Before"), r.Cue(1000, 2000, "go now go now"),
            r.Cue(2000, 3000, "go now go now"), r.Cue(3000, 4000, "After")]
    for answer in ("Recovered", "go now " * 4):
        with patch.object(r, "cached", return_value=[]), patch.object(
            r, "recognize", side_effect=[cues] + [[r.Cue(0, 2000, answer)]] * 2
        ):
            result = r.repair(audio, root)
        notes = (result.parent / "Repair notes.txt").read_text(encoding="utf-8-sig")
        expected = [cues[0], r.Cue(1000, 3000, answer), cues[-1]] if answer == "Recovered" else cues
        if (r.parse_srt(result.with_suffix(".srt")) != expected
                or not notes.strip().endswith("Finished.")
                or ("Retained original" in notes) != (expected == cues)
                or "After" not in result.read_text()):
            raise SystemExit("Repair verification failed")
print("FFmpeg and repair checks passed. Speech recognition was simulated.")
