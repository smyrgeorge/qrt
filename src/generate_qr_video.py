#!/usr/bin/env python3
"""
QR Code Video Generator

This script generates a video containing QR codes from text input.
Each chunk of text is encoded into a separate QR code frame using
the QRT (QR Transfer) protocol.
"""

import argparse
import os
import shutil
import subprocess
import tempfile

import qrcode
from lorem_text import lorem

from protocol import (
    QRTDataFrame,
    QRTFooter,
    QRTHeader,
    compute_crc32,
    generate_session_id,
)


def generate_lorem_ipsum(paragraphs: int = 3) -> str:
    """Generate Lorem Ipsum text."""
    return lorem.paragraphs(paragraphs)


def split_text_into_chunks(text: str, chunk_size: int = 100) -> list[str]:
    """Split text into chunks of specified size."""
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i:i + chunk_size])
    return chunks


def create_protocol_frames(text: str, chunk_size: int) -> list[str]:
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


def generate_qr_code(data: str, output_path: str, box_size: int = 10, border: int = 4) -> None:
    """Generate a QR code image from data."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img.save(output_path)


def create_video_from_images(
    image_dir: str,
    output_path: str,
    fps: int = 2,
    resolution: str = "720x720"
) -> None:
    """Create a video from a sequence of images using ffmpeg."""
    input_pattern = os.path.join(image_dir, "frame_%04d.png")

    # Parse resolution (e.g., "720x720" -> width=720, height=720)
    width, height = resolution.split("x")

    # Build filter with proper ffmpeg syntax (use : for dimensions)
    vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:white"

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", str(fps),
        "-i", input_pattern,
        "-vf", vf,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        output_path
    ]

    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(
        description="Generate a video of QR codes from text input using QRT protocol"
    )
    parser.add_argument(
        "-t", "--text",
        type=str,
        help="Text to encode (if not provided, Lorem Ipsum will be generated)"
    )
    parser.add_argument(
        "-p", "--paragraphs",
        type=int,
        default=3,
        help="Number of Lorem Ipsum paragraphs to generate (default: 3)"
    )
    parser.add_argument(
        "-c", "--chunk-size",
        type=int,
        default=100,
        help="Maximum characters per QR code payload (default: 100)"
    )
    parser.add_argument(
        "-f", "--fps",
        type=int,
        default=2,
        help="Frames per second in output video (default: 2)"
    )
    parser.add_argument(
        "-r", "--resolution",
        type=str,
        default="720x720",
        help="Output video resolution (default: 720x720)"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        default="output.mp4",
        help="Output video filename (default: output.mp4)"
    )

    args = parser.parse_args()

    # Get or generate text
    if args.text:
        text = args.text
    else:
        print(f"Generating {args.paragraphs} paragraphs of Lorem Ipsum...")
        text = generate_lorem_ipsum(args.paragraphs)

    print(f"Total text length: {len(text)} characters")

    # Create protocol frames
    frames = create_protocol_frames(text, args.chunk_size)
    print(f"Created {len(frames)} frames (1 header + {len(frames) - 2} data + 1 footer)")

    # Create temporary directory for QR code images
    temp_dir = tempfile.mkdtemp()

    try:
        # Generate QR codes
        print("Generating QR codes...")
        for i, frame in enumerate(frames):
            frame_path = os.path.join(temp_dir, f"frame_{i:04d}.png")
            generate_qr_code(frame, frame_path)

            # Determine frame type for display
            if i == 0:
                frame_type = "HDR"
            elif i == len(frames) - 1:
                frame_type = "END"
            else:
                frame_type = f"DAT {i}/{len(frames) - 2}"

            print(f"  Frame {i + 1}/{len(frames)}: [{frame_type}] {len(frame)} bytes")

        # Create video
        print(f"Creating video with {args.fps} FPS...")
        create_video_from_images(
            temp_dir,
            args.output,
            fps=args.fps,
            resolution=args.resolution
        )

        print(f"Video saved to: {args.output}")
        print(f"Duration: {len(frames) / args.fps:.1f} seconds")

    finally:
        # Cleanup temporary directory
        shutil.rmtree(temp_dir)


if __name__ == "__main__":
    main()
