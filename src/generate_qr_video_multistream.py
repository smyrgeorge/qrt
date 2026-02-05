#!/usr/bin/env python3
"""
Multi-Stream QR Code Video Generator

This script generates a video containing multiple QR codes per frame,
enabling parallel data transfer for higher throughput.
"""

import argparse
import math
import os
import shutil
import subprocess
import tempfile

import qrcode
from PIL import Image
from lorem_text import lorem

from protocol import (
    QRTDataFrame,
    QRTFooter,
    QRTHeader,
    compute_crc32,
    generate_session_id,
)


# Grid configurations: (columns, rows)
GRID_CONFIGS = {
    1: (1, 1),
    2: (2, 1),
    4: (2, 2),
    5: (3, 2),
    6: (3, 2),
    7: (4, 2),
    8: (4, 2),
    9: (3, 3),
    10: (5, 2),
    11: (4, 3),
    12: (4, 3),
}


def generate_lorem_ipsum(paragraphs: int = 3) -> str:
    """Generate Lorem Ipsum text."""
    return lorem.paragraphs(paragraphs)


def split_text_into_chunks(text: str, chunk_size: int = 100) -> list[str]:
    """Split text into chunks of specified size."""
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i:i + chunk_size])
    return chunks


def create_protocol_frames(text: str, chunk_size: int, channels: int) -> list[str]:
    """Create all protocol frames for the given text."""
    session_id = generate_session_id()
    full_checksum = compute_crc32(text)
    chunks = split_text_into_chunks(text, chunk_size)
    total_chunks = len(chunks)

    frames = []

    # Header frame
    header = QRTHeader(
        session_id=session_id,
        total_chunks=total_chunks,
        total_size=len(text),
        encoding="utf-8",
        checksum=full_checksum,
        channels=channels,
    )
    frames.append(header.encode())

    # Data frames
    for i, chunk in enumerate(chunks):
        data_frame = QRTDataFrame(
            session_id=session_id,
            sequence=i + 1,  # 1-indexed
            total=total_chunks,
            checksum=compute_crc32(chunk),
            payload=chunk,
        )
        frames.append(data_frame.encode())

    # Footer frame
    footer = QRTFooter(
        session_id=session_id,
        checksum=full_checksum,
    )
    frames.append(footer.encode())

    return frames


def generate_qr_code(data: str, box_size: int = 10, border: int = 4) -> Image.Image:
    """Generate a QR code image from data and return as PIL Image."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def create_grid_frame(
    qr_data_list: list[str],
    grid_cols: int,
    grid_rows: int,
    frame_width: int,
    frame_height: int,
    padding: int = 20,
) -> Image.Image:
    """Create a single frame with multiple QR codes arranged in a grid."""
    # Create white background
    frame = Image.new("RGB", (frame_width, frame_height), "white")

    # Calculate cell size
    cell_width = (frame_width - padding * (grid_cols + 1)) // grid_cols
    cell_height = (frame_height - padding * (grid_rows + 1)) // grid_rows
    cell_size = min(cell_width, cell_height)

    # Calculate QR code size (leave some margin within cell)
    qr_size = int(cell_size * 0.95)

    # Calculate box_size for QR generation
    # We need to estimate - start with a reasonable value
    box_size = max(2, qr_size // 50)

    for idx, qr_data in enumerate(qr_data_list):
        if qr_data is None:
            continue

        row = idx // grid_cols
        col = idx % grid_cols

        # Generate QR code
        qr_img = generate_qr_code(qr_data, box_size=box_size, border=2)

        # Resize to fit cell
        qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.LANCZOS)

        # Calculate position (centered in cell)
        x = padding + col * (cell_size + padding) + (cell_size - qr_size) // 2
        y = padding + row * (cell_size + padding) + (cell_size - qr_size) // 2

        # Paste QR code
        frame.paste(qr_img, (x, y))

    return frame


def create_video_from_images(
    image_dir: str,
    output_path: str,
    fps: int = 2,
) -> None:
    """Create a video from a sequence of images using ffmpeg."""
    input_pattern = os.path.join(image_dir, "frame_%04d.png")

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", str(fps),
        "-i", input_pattern,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        output_path
    ]

    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(
        description="Generate a multi-stream QR code video for high-throughput transfer"
    )
    parser.add_argument(
        "-t", "--text",
        type=str,
        help="Text to encode (if not provided, Lorem Ipsum will be generated)"
    )
    parser.add_argument(
        "-p", "--paragraphs",
        type=int,
        default=5,
        help="Number of Lorem Ipsum paragraphs to generate (default: 5)"
    )
    parser.add_argument(
        "-c", "--chunk-size",
        type=int,
        default=400,
        help="Maximum characters per QR code payload (default: 400)"
    )
    parser.add_argument(
        "-s", "--streams",
        type=int,
        default=4,
        choices=list(GRID_CONFIGS.keys()),
        help="Number of parallel streams/QR codes per frame (default: 4)"
    )
    parser.add_argument(
        "-f", "--fps",
        type=int,
        default=5,
        help="Frames per second in output video (default: 5)"
    )
    parser.add_argument(
        "-r", "--resolution",
        type=str,
        default="1080x1080",
        help="Output video resolution (default: 1080x1080)"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="output_multistream.mp4",
        help="Output video filename (default: output_multistream.mp4)"
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Repeat each frame N times for reliability (default: 1)"
    )

    args = parser.parse_args()

    # Parse resolution
    width, height = map(int, args.resolution.split("x"))

    # Get grid configuration
    grid_cols, grid_rows = GRID_CONFIGS[args.streams]

    # Get or generate text
    if args.text:
        text = args.text
    else:
        print(f"Generating {args.paragraphs} paragraphs of Lorem Ipsum...")
        text = generate_lorem_ipsum(args.paragraphs)

    print(f"Total text length: {len(text)} characters")

    # Create protocol frames
    frames = create_protocol_frames(text, args.chunk_size, args.streams)
    total_data_frames = len(frames) - 2  # Exclude header and footer

    print(f"Created {len(frames)} protocol frames")
    print(f"  - 1 header")
    print(f"  - {total_data_frames} data frames")
    print(f"  - 1 footer")
    print(f"Grid layout: {grid_cols}x{grid_rows} ({args.streams} streams)")

    # Calculate video frames needed
    # First frame: header in all positions
    # Middle frames: data distributed across channels
    # Last frame: footer in all positions
    video_frame_count = 2 + math.ceil(total_data_frames / args.streams)

    print(f"Video frames: {video_frame_count} (× {args.repeat} repeat = {video_frame_count * args.repeat})")

    # Calculate theoretical throughput
    payload_per_video_frame = args.chunk_size * args.streams
    throughput_bytes_sec = payload_per_video_frame * args.fps / args.repeat
    print(f"Theoretical throughput: {throughput_bytes_sec:,.0f} bytes/sec ({throughput_bytes_sec * 8 / 1000:.1f} kbps)")

    # Create temporary directory for video frame images
    temp_dir = tempfile.mkdtemp()

    try:
        print("\nGenerating video frames...")
        frame_idx = 0

        # Frame 0: Header (same header in all grid positions)
        header_frame = frames[0]
        qr_data_list = [header_frame] * args.streams
        img = create_grid_frame(qr_data_list, grid_cols, grid_rows, width, height)

        for _ in range(args.repeat):
            img.save(os.path.join(temp_dir, f"frame_{frame_idx:04d}.png"))
            frame_idx += 1

        print(f"  Frame 0: HEADER (×{args.repeat})")

        # Data frames: distribute chunks across streams
        data_frames = frames[1:-1]  # Exclude header and footer

        for batch_idx in range(0, len(data_frames), args.streams):
            batch = data_frames[batch_idx:batch_idx + args.streams]

            # Pad with None if last batch is incomplete
            while len(batch) < args.streams:
                batch.append(None)

            # Create grid frame
            img = create_grid_frame(batch, grid_cols, grid_rows, width, height)

            for _ in range(args.repeat):
                img.save(os.path.join(temp_dir, f"frame_{frame_idx:04d}.png"))
                frame_idx += 1

            seq_start = batch_idx + 1
            seq_end = min(batch_idx + args.streams, len(data_frames))
            print(f"  Frame {batch_idx // args.streams + 1}: DATA {seq_start}-{seq_end} (×{args.repeat})")

        # Final frame: Footer (same footer in all grid positions)
        footer_frame = frames[-1]
        qr_data_list = [footer_frame] * args.streams
        img = create_grid_frame(qr_data_list, grid_cols, grid_rows, width, height)

        for _ in range(args.repeat):
            img.save(os.path.join(temp_dir, f"frame_{frame_idx:04d}.png"))
            frame_idx += 1

        print(f"  Frame {video_frame_count - 1}: FOOTER (×{args.repeat})")

        # Create video
        print(f"\nCreating video at {args.fps} FPS...")
        create_video_from_images(temp_dir, args.output, fps=args.fps)

        actual_duration = frame_idx / args.fps
        print(f"\nVideo saved to: {args.output}")
        print(f"Duration: {actual_duration:.1f} seconds")
        print(f"Effective bitrate: {len(text) / actual_duration:.0f} bytes/sec")

    finally:
        # Cleanup temporary directory
        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    main()
