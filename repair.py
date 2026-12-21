"""Re-transcribe repeated passages with the locally installed Buzz."""
import argparse
import datetime as dt
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

LOCAL = Path(os.environ["LOCALAPPDATA"])
BUZZ = LOCAL / "Programs/Buzz/Buzz.exe"
FFMPEG = BUZZ.parent / "_internal/ffmpeg.exe"
DB = LOCAL / "Buzz/Buzz/Buzz.sqlite"


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    text: str
    speaker: str = ""


def cached(audio):
    if not DB.exists():
        return []
    with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute("select id,file,time_ended from transcription where status='completed' and lower(task)='transcribe' order by time_ended desc")
        for job, file, ended in rows:
            if not file or Path(file) != audio or not ended:
                continue
            if dt.datetime.fromisoformat(ended).timestamp() + 2 < audio.stat().st_mtime:
                continue
            cues = [Cue(a,b,t,s or "") for a,b,t,s in db.execute(
                "select start_time,end_time,text,speaker from transcription_segment where transcription_id=? order by start_time,id", (job,))]
            if cues:
                return cues
    return []


def suspect(cues):
    # Track cue ownership so a repeated phrase can span subtitle boundaries.
    words, owners, hits = [], [], set()
    for i,c in enumerate(cues):
        if i and c.start - cues[i-1].end > 2500:
            words.append(None)
            owners.append(i)
        tokens = re.findall(r"[\w']+", c.text.casefold())
        words.extend(tokens)
        owners.extend([i]*len(tokens))
    i = 0
    while i < len(words):
        for n in range(1,13):
            block = words[i:i+n]
            if len(block) != n or None in block:
                break
            j = i+n
            while words[j:j+n] == block:
                j += n
            if (j-i)//n >= (6 if n == 1 else 4):
                hits.update(range(owners[i],owners[j-1]+1))
                i = j
                break
        else:
            i += 1
            continue
        if len(block) != n or None in block:
            i += 1
    groups = []
    for i in sorted(hits):
        if groups and i == groups[-1][1]+1 and cues[i].start-cues[i-1].end <= 2500:
            groups[-1] = (groups[-1][0],i)
        else:
            groups.append((i,i))
    return groups


def millis(value):
    h,m,s,ms = map(int,re.split("[:,.]",value))
    return ((h*60+m)*60+s)*1000+ms


def parse_srt(path):
    cues = []
    for block in re.split(r"\n\s*\n",path.read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if not lines:
            continue
        ix = next(i for i,line in enumerate(lines) if " --> " in line)
        a,b = lines[ix].split(" --> ")
        cues.append(Cue(millis(a),millis(b)," ".join(lines[ix+1:])))
    return cues


def recognize(audio, folder):
    folder.mkdir()
    proc = subprocess.Popen([str(BUZZ),"add","--hide-gui","--task","transcribe","--language","en","--model-type","whisper","--model-size","large-v3","--srt","-d",str(folder),str(audio)])
    deadline = time.monotonic()+max(1800, audio.stat().st_size/5000)
    while time.monotonic()<deadline:
        files = list(folder.glob("*.srt"))
        if files:
            time.sleep(.5)
            return parse_srt(files[0])
        code = proc.poll()
        if code is not None and code != 0:
            raise RuntimeError(f"Buzz exited with code {code}.")
        if DB.exists():
            with sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True) as db:
                row = db.execute("select status,error_message from transcription where replace(file,char(92),'/')=? order by time_queued desc limit 1",(audio.as_posix(),)).fetchone()
            if row and row[0] in ("failed","canceled","cancelled"):
                raise RuntimeError(row[1] or row[0])
        time.sleep(2)
    raise RuntimeError("Buzz did not finish its job within the waiting period.")


def stamp(ms):
    s,ms = divmod(ms,1000)
    m,s = divmod(s,60)
    h,m = divmod(m,60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_result(out,cues,report):
    subtitles,paras = [],[]
    for i,c in enumerate(cues):
        text = (c.speaker+": " if c.speaker else "")+c.text.strip()
        subtitles.append(f"{i+1}\n{stamp(c.start)} --> {stamp(c.end)}\n{text}")
        if not paras or c.start-cues[i-1].end>1500 or c.speaker!=cues[i-1].speaker or len(paras[-1])>650:
            paras.append(text)
        else:
            paras[-1] += " "+c.text.strip()
    for name,body in [("Transcript.txt","\n\n".join(paras)),("Transcript.srt","\n\n".join(subtitles)),("Repair notes.txt","\n".join(report))]:
        tmp = out/(name+".tmp")
        tmp.write_text(body+"\n",encoding="utf-8-sig")
        tmp.replace(out/name)


def repair(audio,parent):
    audio = audio.resolve(strict=True)
    for exe in (BUZZ,FFMPEG):
        if not exe.is_file():
            raise RuntimeError(f"Missing {exe}")
    out = parent/(audio.stem+" - transcript "+dt.datetime.now().strftime("%Y-%m-%d %H%M%S")+"-"+uuid.uuid4().hex[:4])
    out.mkdir(parents=True)
    print("Output folder:",out,flush=True)
    with tempfile.TemporaryDirectory(prefix="BuzzRepair-") as temp:
        work = Path(temp)
        cues = cached(audio)
        if not cues:
            print("Transcribing the recording in Buzz...",flush=True)
            # A unique filename prevents a previous job being reused by a skip plugin.
            copy = work/(uuid.uuid4().hex+audio.suffix)
            shutil.copyfile(audio,copy)
            cues = recognize(copy,work/"initial")
        groups = suspect(cues)
        report = [f"{len(groups)} possible repetition passages in {audio.name}."]
        write_result(out,cues,report+["Processing."])
        merged, cursor = [],0
        for k,(first,last) in enumerate(groups,1):
            a,b = cues[first].start,cues[last].end
            old = cues[first:last+1]
            merged.extend(cues[cursor:first])
            cursor = last+1
            print(f"Checking passage {k} of {len(groups)} at {stamp(a)}",flush=True)
            reason = "repeat or unclear timing"
            replacement = old
            for attempt,pad in enumerate((0,3500)):
                start = max(0,a-pad)
                clip = work/(uuid.uuid4().hex+".wav")
                try:
                    subprocess.run([str(FFMPEG),"-nostdin","-loglevel","error","-ss",str(start/1000),"-i",str(audio),"-t",str((b+pad-start)/1000),"-vn","-ac","1","-ar","16000",str(clip)],check=True)
                    recovered = recognize(clip,work/f"job-{k}-{attempt}")
                    selected = [c for c in recovered if c.end+start>a and c.start+start<b]
                    if not selected or suspect(selected) or any(c.start+start<a-250 or c.end+start>b+250 for c in selected):
                        continue
                    speakers = {c.speaker for c in old}
                    replacement = [Cue(max(a,c.start+start),min(b,c.end+start),c.text,next(iter(speakers)) if len(speakers)==1 else "") for c in selected]
                    reason = "new Buzz transcription"
                    break
                except (OSError,RuntimeError,subprocess.SubprocessError,ValueError,StopIteration) as error:
                    reason = str(error)
                    break
            report.append(f"{stamp(a)} to {stamp(b)} | "+("Retained original: " if replacement is old else "")+reason)
            merged.extend(replacement)
            write_result(out,merged+cues[cursor:],report+[f"Processed {k}/{len(groups)}."])
        merged.extend(cues[cursor:])
        write_result(out,merged,report+["Finished."])
    return out/"Transcript.txt"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("audio",type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--open",action="store_true")
    args = parser.parse_args()
    transcript = repair(args.audio,args.output or args.audio.resolve().parent)
    print("Finished:",transcript)
    if args.open:
        os.startfile(transcript)
