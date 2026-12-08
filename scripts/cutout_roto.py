#!/usr/bin/env python3
"""
Local Cutout, Rotoscoping (Alpha/Luma Matte), Depth-Sandwich Compositor, and Checkerboard QA.
Zero paid APIs — runs 100% locally via uv:

  uv run --with rembg --with onnxruntime --with pillow --with opencv-python-headless --with numpy \
    python cutout_roto.py <command> ...

Commands:
  cutout-still   Remove background from a photo (neural, dark-on-black, or hybrid-dark);
                 optional Pin-1 editorial B&W grade, red-bleed suppression, and drop shadow.
  roto-video     Extract temporally-smoothed foreground luma matte (+ optional ProRes 4444 RGBA).
  depth-sandwich Composite foreground subject IN FRONT of text/graphic overlay over background video.
  qa-sheet       Build a checkerboard contact sheet of all RGBA PNGs in a directory for visual QA.
"""

import argparse
import math
import os
import subprocess
from pathlib import Path

os.environ.setdefault("U2NET_HOME", str(Path.home() / ".cache" / "u2net"))
Path(os.environ["U2NET_HOME"]).mkdir(parents=True, exist_ok=True)

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def apply_editorial_bw_grade(rgba_np: np.ndarray) -> np.ndarray:
    """Apply Pin-1 Swiss editorial monochrome S-curve grade while preserving alpha."""
    rgb = rgba_np[:, :, :3].astype(np.float32) / 255.0
    alpha = rgba_np[:, :, 3]
    gray = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    gray = np.clip((gray - 0.04) / 0.92, 0.0, 1.0)
    gray = 0.6 * (3 * gray * gray - 2 * gray * gray * gray) + 0.4 * gray
    bw = (np.clip(gray, 0.0, 1.0) * 255.0).astype(np.uint8)
    return np.dstack([bw, bw, bw, alpha])


def add_tactile_shadow(pil_rgba: Image.Image, dx: int = 18, dy: int = 24, blur: int = 44, opacity: float = 0.45) -> Image.Image:
    """Add Pin-1 directional paper-collage drop shadow onto expanded transparent canvas."""
    pad = blur * 2 + max(abs(dx), abs(dy))
    w, h = pil_rgba.size
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    alpha = pil_rgba.split()[3]
    shadow_alpha = alpha.point(lambda p: int(p * opacity))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow.putalpha(shadow_alpha)
    canvas.paste(shadow, (pad + dx, pad + dy), shadow)
    canvas = canvas.filter(ImageFilter.GaussianBlur(radius=blur))
    canvas.paste(pil_rgba, (pad, pad), pil_rgba)
    return canvas


def refine_alpha(alpha_u8: np.ndarray, feather: int = 1, erode: int = 0) -> np.ndarray:
    a = alpha_u8.copy()
    if erode > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode * 2 + 1, erode * 2 + 1))
        a = cv2.erode(a, k, iterations=1)
    if feather > 0:
        ks = feather * 2 + 1
        a = cv2.GaussianBlur(a, (ks, ks), 0)
    return a


def trim_alpha(pil_img: Image.Image, pad: int = 6) -> Image.Image:
    arr = np.array(pil_img)
    ys, xs = np.where(arr[:, :, 3] > 12)
    if len(xs) == 0:
        return pil_img
    return pil_img.crop((
        max(0, int(xs.min()) - pad),
        max(0, int(ys.min()) - pad),
        min(arr.shape[1], int(xs.max()) + pad + 1),
        min(arr.shape[0], int(ys.max()) + pad + 1),
    ))


def mask_dark_on_black(arr_rgb: np.ndarray, luma_thresh: int = 14, close_px: int = 21, use_convex_hull: bool = False) -> np.ndarray:
    """Solid matte for dark subjects on pure black (e.g., Earth hemisphere, dark CCTV cameras)."""
    gray = cv2.cvtColor(arr_rgb, cv2.COLOR_RGB2GRAY)
    bright = (gray > luma_thresh).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close_px, close_px))
    closed = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, k)
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask = np.zeros_like(gray)
    if use_convex_hull and contours:
        big = max(contours, key=cv2.contourArea)
        cv2.drawContours(mask, [cv2.convexHull(big)], -1, 255, -1)
    else:
        for c in contours:
            if cv2.contourArea(c) > 2000:
                cv2.drawContours(mask, [c], -1, 255, -1)
    return mask


def cmd_cutout_still(args):
    from rembg import new_session, remove

    inp = Image.open(args.input).convert("RGBA")
    arr_raw = np.array(inp)

    if args.mode == "dark-on-black":
        a = mask_dark_on_black(
            arr_raw[:, :, :3],
            luma_thresh=args.luma_thresh,
            close_px=args.close_px,
            use_convex_hull=args.convex_hull,
        )
        arr = arr_raw.copy()
        arr[:, :, 3] = a
    else:
        session = new_session(args.model)
        cut = remove(inp, session=session, alpha_matting=args.alpha_matting)
        arr = np.array(cut)
        if args.mode == "hybrid-dark":
            # Rescue dark neutral props/silhouettes (desks, chairs, dark suits) missed by saliency
            r, g, b = arr_raw[:, :, 0].astype(int), arr_raw[:, :, 1].astype(int), arr_raw[:, :, 2].astype(int)
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            is_red = (r - np.maximum(g, b)) > 35
            dark_obj = (luma < 110) & (~is_red)
            dark_mask = cv2.morphologyEx(dark_obj.astype(np.uint8) * 255, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
            dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
            a_comb = np.maximum(arr[:, :, 3], dark_mask)
            num_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats((a_comb > 80).astype(np.uint8))
            keep = np.zeros_like(a_comb)
            for li in range(1, num_lbl):
                if stats[li, cv2.CC_STAT_AREA] > 2500:
                    keep[lbls == li] = 255
            arr = arr_raw.copy()
            arr[:, :, 3] = np.minimum(a_comb, keep)

    if args.suppress_red:
        r = arr_raw[:, :, 0].astype(int)
        g = arr_raw[:, :, 1].astype(int)
        b = arr_raw[:, :, 2].astype(int)
        arr[:, :, 3][(r - np.maximum(g, b)) > 35] = 0

    arr[:, :, 3] = refine_alpha(arr[:, :, 3], feather=args.feather, erode=args.erode)
    if args.editorial_bw:
        arr = apply_editorial_bw_grade(arr)
    out_img = Image.fromarray(arr, mode="RGBA")
    if args.trim:
        out_img = trim_alpha(out_img)
    if args.shadow:
        out_img = add_tactile_shadow(out_img, dx=args.shadow_dx, dy=args.shadow_dy, blur=args.shadow_blur, opacity=args.shadow_opacity)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path)
    print(f"Saved cutout: {out_path} ({out_img.size[0]}x{out_img.size[1]}, mode={args.mode})")


def cmd_roto_video(args):
    from rembg import new_session, remove

    session = new_session(args.model)
    cap = cv2.VideoCapture(args.input)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"Rotoscoping {args.input}: {w}x{h} @ {fps:.2f}fps, {total} frames using model={args.model}")

    matte_out = Path(args.matte_out)
    matte_out.parent.mkdir(parents=True, exist_ok=True)

    masks = []
    idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mask = remove(Image.fromarray(rgb), session=session, only_mask=True)
        m = np.array(mask)
        if m.ndim == 3:
            m = m[:, :, 0]
        m = refine_alpha(m, feather=args.feather, erode=args.erode)
        masks.append(m.astype(np.float32))
        idx += 1
        if idx % 30 == 0 or idx == total:
            print(f"  Processed {idx}/{total} frames")
    cap.release()

    n = len(masks)
    smoothed = []
    for i in range(n):
        if args.temporal_smooth and n >= 3:
            sm = 0.2 * masks[max(0, i - 1)] + 0.6 * masks[i] + 0.2 * masks[min(n - 1, i + 1)]
        else:
            sm = masks[i]
        smoothed.append(np.clip(sm, 0, 255).astype(np.uint8))

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", f"{fps:.6f}",
        "-i", "-",
        "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p",
        str(matte_out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for m in smoothed:
        proc.stdin.write(m.tobytes())
    proc.stdin.close()
    proc.wait()
    print(f"Saved luma matte: {matte_out}")

    if args.rgba_mov:
        rgba_path = Path(args.rgba_mov)
        rgba_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-i", args.input,
            "-i", str(matte_out),
            "-filter_complex", "[0:v][1:v]alphamerge[out]",
            "-map", "[out]", "-map", "0:a?",
            "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
            "-c:a", "copy",
            str(rgba_path),
        ], check=True)
        print(f"Saved ProRes 4444 RGBA: {rgba_path}")


def cmd_depth_sandwich(args):
    """Composite: bg_video -> mid_overlay (RGBA PNG/MOV) -> fg_video masked by luma_matte."""
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fg = args.fg or args.bg
    filter_complex = (
        "[0:v][1:v]overlay=0:0:shortest=1[bg_mid];"
        "[2:v][3:v]alphamerge[fg_cut];"
        "[bg_mid][fg_cut]overlay=0:0:shortest=1[out]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", args.bg,
        "-i", args.mid_overlay,
        "-i", fg,
        "-i", args.matte,
        "-filter_complex", filter_complex,
        "-map", "[out]", "-map", "0:a?",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        str(out_path),
    ], check=True)
    print(f"Saved depth-sandwich composite: {out_path}")


def cmd_qa_sheet(args):
    """Build checkerboard QA sheet of all RGBA PNGs in a directory for visual edge inspection."""
    src_dir = Path(args.dir)
    files = sorted(src_dir.glob("*.png"))
    if not files:
        raise SystemExit(f"No PNG files found in {src_dir}")
    cols = args.cols
    rows = math.ceil(len(files) / cols)
    tw, th, lh = args.tile_w, args.tile_h, 24
    W, H = cols * tw, rows * (th + lh)

    chk = np.zeros((H, W, 3), dtype=np.uint8)
    for y in range(0, H, 16):
        for x in range(0, W, 16):
            chk[y : y + 16, x : x + 16] = (54, 58, 68) if ((x // 16 + y // 16) % 2 == 0) else (34, 38, 46)
    sheet = Image.fromarray(chk)
    draw = ImageDraw.Draw(sheet)

    for i, fp in enumerate(files):
        r, c = i // cols, i % cols
        x0, y0 = c * tw, r * (th + lh)
        draw.rectangle([x0, y0, x0 + tw, y0 + lh], fill=(18, 20, 28))
        draw.text((x0 + 6, y0 + 5), fp.name[:32], fill=(230, 235, 250))
        im = Image.open(fp).convert("RGBA")
        im.thumbnail((tw - 18, th - 18), Image.Resampling.LANCZOS)
        sheet.paste(im, (x0 + (tw - im.width) // 2, y0 + lh + (th - im.height) // 2), im)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=92)
    print(f"Saved QA checkerboard sheet ({len(files)} cutouts): {out_path}")


def main():
    p = argparse.ArgumentParser(description="Local cutout, video rotoscoping, depth-sandwich, and QA sheet tool")
    sub = p.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("cutout-still")
    p1.add_argument("-i", "--input", required=True)
    p1.add_argument("-o", "--output", required=True)
    p1.add_argument("--mode", default="neural", choices=["neural", "dark-on-black", "hybrid-dark"])
    p1.add_argument("--model", default="isnet-general-use", help="rembg model: isnet-general-use, birefnet-general, u2net")
    p1.add_argument("--alpha-matting", action="store_true")
    p1.add_argument("--suppress-red", action="store_true", help="Remove crimson/red background bleed (R-max(G,B)>35)")
    p1.add_argument("--luma-thresh", type=int, default=14, help="dark-on-black threshold")
    p1.add_argument("--close-px", type=int, default=21, help="dark-on-black morphological close kernel")
    p1.add_argument("--convex-hull", action="store_true", help="dark-on-black convex hull fill (for planets/spheres)")
    p1.add_argument("--feather", type=int, default=1)
    p1.add_argument("--erode", type=int, default=0)
    p1.add_argument("--trim", action="store_true", default=True)
    p1.add_argument("--editorial-bw", action="store_true", help="Apply Pin-1 high-contrast B&W S-curve grade")
    p1.add_argument("--shadow", action="store_true", help="Add Pin-1 tactile directional drop shadow")
    p1.add_argument("--shadow-dx", type=int, default=18)
    p1.add_argument("--shadow-dy", type=int, default=24)
    p1.add_argument("--shadow-blur", type=int, default=44)
    p1.add_argument("--shadow-opacity", type=float, default=0.45)
    p1.set_defaults(func=cmd_cutout_still)

    p2 = sub.add_parser("roto-video")
    p2.add_argument("-i", "--input", required=True)
    p2.add_argument("--matte-out", required=True, help="Output grayscale Luma Matte MP4")
    p2.add_argument("--rgba-mov", default=None, help="Optional ProRes 4444 RGBA .mov output")
    p2.add_argument("--model", default="isnet-general-use")
    p2.add_argument("--feather", type=int, default=1)
    p2.add_argument("--erode", type=int, default=0)
    p2.add_argument("--temporal-smooth", action="store_true", default=True)
    p2.set_defaults(func=cmd_roto_video)

    p3 = sub.add_parser("depth-sandwich")
    p3.add_argument("--bg", required=True, help="Background video")
    p3.add_argument("--mid-overlay", required=True, help="Middle layer RGBA graphic/text video or PNG")
    p3.add_argument("--matte", required=True, help="Luma matte MP4 from roto-video")
    p3.add_argument("--fg", default=None, help="Foreground video (defaults to --bg)")
    p3.add_argument("-o", "--output", required=True)
    p3.set_defaults(func=cmd_depth_sandwich)

    p4 = sub.add_parser("qa-sheet")
    p4.add_argument("-d", "--dir", required=True, help="Directory with RGBA PNG cutouts")
    p4.add_argument("-o", "--output", required=True, help="Output JPEG checkerboard QA sheet")
    p4.add_argument("--cols", type=int, default=4)
    p4.add_argument("--tile-w", type=int, default=240)
    p4.add_argument("--tile-h", type=int, default=300)
    p4.set_defaults(func=cmd_qa_sheet)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
