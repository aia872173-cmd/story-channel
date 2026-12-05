import os, subprocess, math
from common import duration


def make_clip(img, audio, out, w, h, idx, fps=25):
    dur = duration(audio) + 0.35
    frames = math.ceil(dur * fps)
    if idx % 2 == 0:
        z = "min(zoom+0.0006,1.15)"
    else:
        z = "if(eq(on,1),1.15,max(zoom-0.0006,1.0))"
    vf = (f"scale={2*w}:{2*h}:force_original_aspect_ratio=increase,crop={2*w}:{2*h},"
          f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},format=yuv420p")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", img, "-i", audio, "-vf", vf,
                           "-af", "apad", "-frames:v", str(frames), "-shortest",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                           "-c:a", "aac", "-ar", "44100", "-ac", "2", out])


def assemble(clips, out):
    lst = out + ".txt"
    with open(lst, "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                           "-i", lst, "-c", "copy", out])
