"""python -m clipfinder <command>"""
import argparse
import importlib.util
import shutil
import sys

from . import settings


def check():
    """What's set up and what isn't."""
    ok = True

    def line(good, name, note):
        print(f"[{'ok' if good else '--'}] {name}: {note}")
        return good
    try:
        from . import media
        ok &= line(True, "ffmpeg", media.tool("ffmpeg"))
        ok &= line(True, "ffprobe", media.tool("ffprobe"))
        line(media.has_nvenc(), "NVIDIA video encoding", "yes" if media.has_nvenc() else "no, the CPU will be used (slower, same result)")
    except (SystemExit, ImportError) as e:
        ok = line(False, "ffmpeg", e)
    for module, package in (("numpy", "numpy"), ("faster_whisper", "faster-whisper"), ("PIL", "pillow")):
        found = importlib.util.find_spec(module) is not None
        ok &= line(found, package, "installed" if found else "missing: pip install -r requirements.txt")
    ok &= line(settings.FONT.is_file(), "font", settings.FONT)
    if settings.END_CARD:
        ok &= line(settings.END_CARD.is_file(), "end card", settings.END_CARD)
    if settings.AI_COMMAND:
        exe = settings.AI_COMMAND.split()[0].strip('"')
        ok &= line(bool(shutil.which(exe)), "AI command", settings.AI_COMMAND)
    else:
        line(False, "AI command", "not set, so clips come from loudness and reactions only (optional)")
    print(f"     recordings' files: {settings.DATA}\n     exports: {settings.EXPORTS}")
    print("Ready." if ok else "Something is missing: see the lines marked [--] above.")
    return 0 if ok else 1


def main():
    for stream in (sys.stdout, sys.stderr):              # titles can hold any character; an old console can't show them all
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="python -m clipfinder", description="Find, review and export clips from stream recordings.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="see whether everything is set up")
    p = sub.add_parser("add", help="prepare a recording and find its clips")
    p.add_argument("recording")
    p.add_argument("--name", help="folder name (default: the file's name)")
    p.add_argument("--title", help="title on the review page (default: the file's name)")
    p.add_argument("--repick", action="store_true", help="choose the clips again (the old list and votes are kept as copies)")
    sub.add_parser("serve", help="run the review pages")
    p = sub.add_parser("export", help="make video files of the clips voted yes")
    p.add_argument("name", help="the recording's folder name")
    p.add_argument("--only", nargs="+", default=[], metavar="ID", help="just these clips, whatever their vote")
    p.add_argument("--tag", help="only clips with this tag")
    p.add_argument("--wide", action="store_true", help="as recorded, with your cuts, no captions or title")
    p.add_argument("--no-captions", action="store_true")
    sub.add_parser("watch", help="prepare every new recording that lands in CLIPFINDER_WATCH")
    args = ap.parse_args()
    if args.command == "check":
        return check()
    if args.command == "add":
        from . import pipeline
        pipeline.add(args.recording, args.name, args.title, args.repick)
    elif args.command == "serve":
        from . import server
        server.serve()
    elif args.command == "export":
        from . import export
        export.export(args.name, args.only, args.tag, args.wide, args.no_captions)
    elif args.command == "watch":
        from . import watch
        watch.watch()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as e:
        sys.exit(f"Stopped: {e}")
