# Buzz transcription and repeat repair for Windows

Give the next agent this request, replacing the two paths.

> Read AGENTS.md and README.md. Set up and verify Buzz on this Windows PC. Transcribe "D:\Audio\meeting.m4a" locally in English, run repeat repair, save under "D:\Results", and report the three output paths and any passages needing review.

## First run

1. Open [the public repository](https://github.com/joeymeboe/buzz-transcription). Use Code → Download ZIP and extract everything, or run `git clone https://github.com/joeymeboe/buzz-transcription.git`. Open PowerShell in the folder containing repair.py.
2. Install [Python for Windows](https://www.python.org/downloads/windows/) 3.13 with Python on PATH. Reopen PowerShell and run `python.exe --version`. No pip packages are needed.
3. Install the Windows build of [Buzz 1.4.5](https://github.com/chidiwilliams/buzz/releases/tag/v1.4.5) for the current user. This is the version used on the original PC. Keep all installer parts together if split. The scripts expect these locations. If installed elsewhere, adjust BUZZ and FFMPEG in repair.py.

   - `%LOCALAPPDATA%\Programs\Buzz\Buzz.exe`
   - `%LOCALAPPDATA%\Programs\Buzz\_internal\ffmpeg.exe`
   - `%LOCALAPPDATA%\Buzz\Buzz\Buzz.sqlite` for optional history lookup

4. Launch Buzz. Import a short non-sensitive English speech clip, choose Transcribe, English, Whisper and large-v3. Allow the model download and wait for a successful transcript. The original model cache is under `%LOCALAPPDATA%\Buzz\Buzz\Cache\models\whisper\large-v3.pt`. No cloud API key is required. Leave disk space for the model, a full temporary media copy and WAV clips.
5. Run `python.exe check.py`. It checks executable paths, runs FFmpeg and simulates recognition for both repair outcomes. Resolve any model warning by checking the download in Buzz.
6. Test the command below with a **different filename** for a short known speech clip so the history lookup misses. Confirm the console says “Transcribing the recording in Buzz”, then compare the words and timing with the clip.

## Run one recording

Double-click **Choose audio.cmd** and pick an audio or video file. This launches select.ps1 and opens the finished text. Alternatively, run this from the extracted folder with your actual paths.

```powershell
python.exe .\repair.py "D:\Audio\meeting.m4a" --output "D:\Results"
```

Add `--open` to open the text automatically. Omit `--output` to save beside the recording. Each run creates a new timestamped folder with a short random suffix. Keep the console open. Run files one at a time.

## Verify the result

- **Transcript.txt** contains paragraphs. Check names, numbers and the last spoken sentence.
- **Transcript.srt** contains timed subtitles. Compare the first and last cues with playback. An empty transcript needs investigation even if processing finished.
- **Repair notes.txt** must end with **Finished.** Earlier files are checkpoints. Listen to the listed time ranges, especially “Retained original” entries. Real speech can repeat too. Keep manual edits in a separate copy.

The script reuses a completed Buzz transcription at the same path if its completion time covers the file modification time. This can reuse different language or model settings. To force fresh recognition, use a uniquely named copy. New jobs use local Whisper large-v3 in English. Existing speaker labels may carry over. Fresh SRT jobs do not request speaker identification.

The detector flags six identical consecutive words or four consecutive copies of a phrase up to twelve words long. FFmpeg extracts the passage as 16 kHz mono audio. Buzz retries it, with up to 3.5 seconds of extra context on each side if necessary. The script keeps the original when timing or repetition checks fail. It cannot detect every recognition error.

## Troubleshooting

- Picker blocked or no window? Use the PowerShell command directly. If Python opens the Store, fix PATH or the Windows app execution alias.
- Missing file or permission error? Download synced recordings locally, choose a writable output folder and allow Python, FFmpeg and Buzz to share the same user's temporary directory.
- Timeout, model error or no SRT? Inspect the Buzz queue, check free space and memory, and try a short clip in the desktop app. The script waits at least 30 minutes per job unless an error is detected. Check for a still-running job before retrying. Other Buzz versions may change CLI options or database columns.
- Temporary copies are normally removed after processing. Buzz can retain transcription history locally. Use a private output location and follow local retention requirements.
