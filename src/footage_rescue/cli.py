"""命令行入口（同时作为 macOS 原生客户端的 JSON-Lines 进程桥）。

  footage-rescue analyze <参考样本> [--json]
  footage-rescue auto-match <损坏文件> [--dir 目录]
  footage-rescue inspect-preview <损坏文件> --ref <参考样本> --preview-dir <目录> [--progress]
  footage-rescue repair --ref <参考样本> <损坏文件> [-o 输出] [--json] [--progress]
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .matcher import auto_match
from .profile import load_reference
from .repair import inspect_and_preview, repair
from .scanner import CancelledError


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2), flush=True)


def _emit_jsonl(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def _make_progress_cb(enabled: bool):
    if not enabled:
        return None

    def cb(phase: str, done: int, total: int, message: str) -> None:
        pct = (done / total) if total > 0 else 0.0
        _emit_jsonl({
            "event": "progress",
            "phase": phase,
            "done": done,
            "total": total,
            "percent": round(min(max(pct, 0.0), 1.0), 4),
            "message": message,
        })

    return cb


def cmd_analyze(args: argparse.Namespace) -> int:
    prof = load_reference(args.file)
    if args.json:
        _print_json(prof.summary())
        return 0
    print(f"文件：{prof.path}")
    print(f"品牌标识：{prof.major_brand!r}  影片时间刻度：{prof.movie_timescale}")
    print(f"块交织顺序：{prof.chunk_order}")
    for t in prof.tracks:
        s = t.summary()
        line = f"  轨道 {s['track_id']} [{s['handler']}] {s['codec']} → {s['kind']}"
        if t.kind == "video":
            line += (f"，{s['video_codec']}，{s['samples']} 帧，B 帧={s['has_bframes']}，"
                     f"最大帧 {s['max_sample_size']} 字节")
        elif t.kind == "fixed":
            line += f"，每样本 {s['fixed_sample_size']} 字节，每块约 {s['samples_per_chunk']} 样本"
        else:
            line += f"（{t.reason}）"
        print(line)
    return 0


def cmd_auto_match(args: argparse.Namespace) -> int:
    res = auto_match(args.broken, args.dir, lang=args.lang)
    _print_json(res)
    return 0


def cmd_inspect_preview(args: argparse.Namespace) -> int:
    cb = _make_progress_cb(args.progress)
    result = inspect_and_preview(
        args.broken,
        args.ref,
        args.preview_dir,
        max_preview_seconds=args.seconds,
        progress_cb=cb,
        lang=args.lang,
    )
    s = result.summary()
    if args.progress:
        _emit_jsonl({"event": "done", "result": s})
    else:
        _print_json(s)
    return 0


def cmd_repair(args: argparse.Namespace) -> int:
    cb = _make_progress_cb(args.progress)
    result = repair(args.broken, args.ref, args.output, progress_cb=cb, lang=args.lang)
    s = result.summary()
    if args.progress:
        _emit_jsonl({"event": "done", "result": s})
        return 0
    if args.json:
        _print_json(s)
        return 0
    print(f"品牌：{s['brand'] or '未识别'}")
    print(f"输出：{s['output']}")
    print(f"时长：{s['duration_seconds']} 秒   数据识别率：{s['recovered_ratio']:.1%}"
          f"   停止原因：{s['stop_reason']}")
    for t in s["tracks"]:
        extra = f"，关键帧 {t['keyframes']}" if t["keyframes"] is not None else ""
        print(f"  轨道 {t['track_id']} [{t['handler']}] {t['codec']}：{t['samples']} 样本"
              f"{extra}，{t['seconds']} 秒")
    for w in s["warnings"]:
        print(f"⚠️  {w}")
    for tip in s["tips"]:
        print(f"💡 {tip}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="footage-rescue", description="相机断电损坏视频无损修复")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("analyze", help="分析参考样本的结构")
    a.add_argument("file")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_analyze)

    m = sub.add_parser("auto-match", help="自动诊断损坏文件并匹配同目录参考样本")
    m.add_argument("broken")
    m.add_argument("--dir", default=None, help="可选：指定参考样本搜索目录")
    m.add_argument("--lang", choices=("zh", "en"), default="zh")
    m.set_defaults(func=cmd_auto_match)

    ip = sub.add_parser("inspect-preview", help="只读扫描并生成前几秒原生可播预览")
    ip.add_argument("broken")
    ip.add_argument("--ref", required=True)
    ip.add_argument("--preview-dir", default=None, help="预览片与缩略图输出目录")
    ip.add_argument("--seconds", type=float, default=6.0)
    ip.add_argument("--progress", action="store_true", help="输出 JSON-Lines 实时进度")
    ip.add_argument("--lang", choices=("zh", "en"), default="zh")
    ip.set_defaults(func=cmd_inspect_preview)

    r = sub.add_parser("repair", help="修复损坏文件并无损导出")
    r.add_argument("broken", help="损坏文件（.RSV / .MDT / 打不开的 .MP4 等）")
    r.add_argument("--ref", required=True, help="同机身同参数拍摄的正常视频")
    r.add_argument("-o", "--output", help="输出路径（默认：<原名>.repaired.<参考扩展名>）")
    r.add_argument("--json", action="store_true")
    r.add_argument("--progress", action="store_true", help="输出 JSON-Lines 实时进度")
    r.add_argument("--lang", choices=("zh", "en"), default="zh")
    r.set_defaults(func=cmd_repair)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    use_jsonl = getattr(args, "progress", False)
    try:
        return args.func(args)
    except CancelledError as e:
        if use_jsonl:
            _emit_jsonl({"event": "cancelled", "message": str(e)})
        else:
            print(f"已取消：{e}", file=sys.stderr)
        return 130
    except (ValueError, OSError) as e:
        if use_jsonl:
            _emit_jsonl({"event": "error", "message": str(e)})
        else:
            print(f"错误：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
