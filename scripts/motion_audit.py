#!/usr/bin/env python3
"""
Motion Forensics & Post-Render Optical Flow Auditor.
Zero paid APIs — runs locally via:
  uv run --with opencv-python-headless --with numpy --with pillow python motion_audit.py <cmd> ...

Commands:
  extract   Measure per-frame affine camera trajectory (x, y, s) + optical flow (vx, vy, mag, diff)
            and export dense 5-frame decoding sheets for exact word/cut timing.
  compare   Compare original vs rendered video frame-by-frame (err_dx, err_dy, err_mag per scene),
            build a 12-moment [ORIG | NEW] visual QA grid, and render a synced hstack comparison MP4.
"""

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


def analyze_flow(path: Path):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    prev_small = None
    prev_full = None
    frames = []
    flow_rows = []
    affine_rows = []
    idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
        full_g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small_g = cv2.cvtColor(cv2.resize(frame, (180, 320)), cv2.COLOR_BGR2GRAY)
        if prev_small is None:
            flow_rows.append({"f": 0, "dx": 0.0, "dy": 0.0, "mag": 0.0, "diff": 0.0})
            affine_rows.append({"f": 0, "dx": 0.0, "dy": 0.0, "ds": 1.0})
        else:
            fl = cv2.calcOpticalFlowFarneback(prev_small, small_g, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            dx = float(np.mean(fl[:, :, 0]))
            dy = float(np.mean(fl[:, :, 1]))
            mag = float(np.mean(np.hypot(fl[:, :, 0], fl[:, :, 1])))
            diff = float(np.mean(cv2.absdiff(prev_small, small_g)))
            flow_rows.append({
                "f": idx,
                "dx": round(dx, 3),
                "dy": round(dy, 3),
                "mag": round(mag, 3),
                "diff": round(diff, 2),
            })
            # Affine partial 2D on full-res grayscale
            adx, ady, ads = 0.0, 0.0, 1.0
            pts = cv2.goodFeaturesToTrack(prev_full, maxCorners=220, qualityLevel=0.01, minDistance=12)
            if pts is not None and len(pts) >= 6:
                pts2, st, _ = cv2.calcOpticalFlowPyrLK(prev_full, full_g, pts, None, winSize=(21, 21), maxLevel=3)
                g1, g2 = pts[st.flatten() == 1], pts2[st.flatten() == 1]
                if len(g1) >= 6:
                    M, _ = cv2.estimateAffinePartial2D(g1, g2, method=cv2.RANSAC, ransacReprojThreshold=3.0)
                    if M is not None:
                        adx, ady = float(M[0, 2]), float(M[1, 2])
                        ads = float(np.hypot(M[0, 0], M[0, 1]))
                        h, w = full_g.shape
                        if abs(adx) > w * 0.6 or abs(ady) > h * 0.6 or ads < 0.7 or ads > 1.45:
                            adx, ady, ads = 0.0, 0.0, 1.0
            affine_rows.append({"f": idx, "dx": round(adx, 2), "dy": round(ady, 2), "ds": round(ads, 4)})
        prev_small = small_g
        prev_full = full_g
        idx += 1
    cap.release()
    return frames, fps, flow_rows, affine_rows


def save_dense_sheets(frames, fps, out_dir: Path, step: int = 5):
    h0, w0 = frames[0].shape[:2]
    tw = 160
    th = int(tw * h0 / w0)
    cols, pad, lh = 8, 6, 20
    chunk = 48 * step
    part = 1
    for start in range(0, len(frames), chunk):
        items = [(i, frames[i]) for i in range(start, min(start + chunk, len(frames)), step)]
        rows = math.ceil(len(items) / cols)
        canvas = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + lh + pad) + pad), (14, 14, 18))
        draw = ImageDraw.Draw(canvas)
        for idx, (fi, bgr) in enumerate(items):
            r, c = idx // cols, idx % cols
            x, y = pad + c * (tw + pad), pad + r * (th + lh + pad)
            im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(im, (x, y + lh))
            draw.text((x + 4, y + 3), f"f{fi:03d} ({fi/fps:.2f}s)", fill=(240, 240, 245))
        p = out_dir / f"dense_part{part}.jpg"
        canvas.save(p, quality=90)
        print("Saved:", p)
        part += 1


def cmd_extract(args):
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    frames, fps, flow_rows, affine_rows = analyze_flow(Path(args.input))
    cuts = [r["f"] for r in flow_rows if r["diff"] > args.cut_thresh]
    # Merge adjacent cut frames
    merged_cuts = []
    for c in cuts:
        if not merged_cuts or c - merged_cuts[-1] > int(fps * 0.35):
            merged_cuts.append(c)

    bounds = [0] + merged_cuts + [len(frames)]
    scenes = {}
    for si in range(len(bounds) - 1):
        a, b = bounds[si], bounds[si + 1] - 1
        cx, cy, cs = 0.0, 0.0, 1.0
        pts = []
        for f in range(a, b + 1):
            if f > a:
                cx += affine_rows[f]["dx"]
                cy += affine_rows[f]["dy"]
                cs *= affine_rows[f]["ds"]
            pts.append({
                "f": f,
                "x": round(cx, 1),
                "y": round(cy, 1),
                "s": round(cs, 4),
                "flow_dx": flow_rows[f]["dx"],
                "flow_dy": flow_rows[f]["dy"],
                "flow_mag": flow_rows[f]["mag"],
            })
        scenes[f"s{si+1}"] = pts
        print(f"s{si+1:2d} f{a:03d}..f{b:03d} | end x={cx:7.1f} y={cy:7.1f} s={cs:.3f} | max_flow={max(p['flow_mag'] for p in pts):.2f}")

    (out_dir / "camera_track.json").write_text(json.dumps({
        "fps": round(fps, 3),
        "total_frames": len(frames),
        "detected_cuts": merged_cuts,
        "scenes": scenes,
    }, indent=2))
    save_dense_sheets(frames, fps, out_dir, step=args.step)
    print(f"Extracted {len(frames)} frames @ {fps:.2f}fps -> {out_dir}")


def cmd_compare(args):
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    fo, fps_o, fl_o, _ = analyze_flow(Path(args.orig))
    fr, fps_r, fl_r, _ = analyze_flow(Path(args.rep))
    n = min(len(fl_o), len(fl_r))

    mo = np.array([[r["dx"], r["dy"], r["mag"]] for r in fl_o[:n]])
    mr = np.array([[r["dx"], r["dy"], r["mag"]] for r in fl_r[:n]])

    print(f"=== OPTICAL FLOW AUDIT ({n} frames) ===")
    chunk = max(1, n // 8)
    for i in range(0, n, chunk):
        j = min(n, i + chunk)
        print(
            f"  f{i:03d}-f{j-1:03d} | err_dx={np.mean(np.abs(mo[i:j,0]-mr[i:j,0])):.2f} "
            f"err_dy={np.mean(np.abs(mo[i:j,1]-mr[i:j,1])):.2f} "
            f"err_mag={np.mean(np.abs(mo[i:j,2]-mr[i:j,2])):.2f}"
        )

    # 12 evenly spaced side-by-side moments
    idxs = [int(i * (n - 1) / 11) for i in range(12)]
    tw, th, gp, pad, lh = 220, 391, 6, 14, 24
    pw = tw * 2 + gp
    canvas = Image.new("RGB", (3 * (pw + pad) + pad, 4 * (th + lh + pad) + pad), (12, 14, 20))
    draw = ImageDraw.Draw(canvas)
    for k, fn in enumerate(idxs):
        r, c = k // 3, k % 3
        x, y = pad + c * (pw + pad), pad + r * (th + lh + pad)
        draw.text((x + 4, y + 4), f"f{fn:03d} ({fn/fps_o:.2f}s) [ORIG|NEW]", fill=(230, 236, 255))
        canvas.paste(Image.fromarray(cv2.cvtColor(fo[fn], cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS), (x, y + lh))
        canvas.paste(Image.fromarray(cv2.cvtColor(fr[fn], cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS), (x + tw + gp, y + lh))
    grid_path = out_dir / "qa_side_by_side.jpg"
    canvas.save(grid_path, quality=92)
    print("Saved visual QA grid:", grid_path)

    if args.hstack_mp4:
        mp4_path = out_dir / "side_by_side.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-i", args.orig, "-i", args.rep,
            "-filter_complex", "[0:v]scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:black[v0];[1:v]scale=720:1280[v1];[v0][v1]hstack=inputs=2[out]",
            "-map", "[out]", "-map", "1:a?", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "copy",
            str(mp4_path),
        ], check=True)
        print("Saved side-by-side MP4:", mp4_path)


def main():
    p = argparse.ArgumentParser(description="Motion forensics & post-render optical flow auditor")
    sub = p.add_subparsers(dest="cmd", required=True)

    pe = sub.add_parser("extract")
    pe.add_argument("-i", "--input", required=True)
    pe.add_argument("-o", "--output", required=True)
    pe.add_argument("--step", type=int, default=5, help="Frame stride for dense sheets")
    pe.add_argument("--cut-thresh", type=float, default=24.0)
    pe.set_defaults(func=cmd_extract)

    pc = sub.add_parser("compare")
    pc.add_argument("--orig", required=True)
    pc.add_argument("--rep", required=True)
    pc.add_argument("-o", "--output", required=True)
    pc.add_argument("--hstack-mp4", action="store_true", default=True)
    pc.set_defaults(func=cmd_compare)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
