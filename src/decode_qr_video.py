#!/usr/bin/env python3
"""
QR Code Video Decoder

This script decodes a video containing QR codes and extracts the original
message using the QRT (QR Transfer) protocol.
"""

import argparse
import sys

import cv2
from pyzbar import pyzbar

from protocol import (
    QRTDataFrame,
    QRTFooter,
    QRTHeader,
    compute_crc32,
    parse_frame_type,
)


def decode_qr_from_frame(frame) -> list[str]:
    """Decode all QR codes from a video frame."""
    decoded_data = []

    # Convert to grayscale for better detection
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Try decoding with pyzbar
    qr_codes = pyzbar.decode(gray)

    for qr in qr_codes:
        try:
            data = qr.data.decode("utf-8")
            decoded_data.append(data)
        except UnicodeDecodeError:
            continue

    return decoded_data


def process_video(video_path: str, sample_rate: int = 1, verbose: bool = False):
    """
    Process video and extract QRT protocol frames.

    Args:
        video_path: Path to the video file
        sample_rate: Process every Nth frame (1 = all frames)
        verbose: Print detailed progress

    Returns:
        Tuple of (header, data_frames dict, footer) or raises exception
    """
    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise ValueError(f"Could not open video file: {video_path}")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)

    print(f"Video: {total_frames} frames at {fps:.1f} FPS")

    header = None
    footer = None
    data_frames: dict[int, QRTDataFrame] = {}  # sequence -> frame
    seen_raw: set[str] = set()  # Track seen QR data to avoid reprocessing

    frame_num = 0
    processed = 0
    decoded_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_num += 1

        # Sample rate - skip frames for faster processing
        if frame_num % sample_rate != 0:
            continue

        processed += 1

        # Decode QR codes from this frame
        qr_data_list = decode_qr_from_frame(frame)

        for qr_data in qr_data_list:
            # Skip if we've seen this exact data before
            if qr_data in seen_raw:
                continue
            seen_raw.add(qr_data)

            # Parse frame type
            frame_type = parse_frame_type(qr_data)
            if frame_type is None:
                if verbose:
                    print(f"  Frame {frame_num}: Non-QRT QR code, skipping")
                continue

            decoded_count += 1

            if frame_type == "HDR":
                header = QRTHeader.decode(qr_data)
                if verbose:
                    print(f"  Frame {frame_num}: HDR - session={header.session_id}, "
                          f"chunks={header.total_chunks}, size={header.total_size}")

            elif frame_type == "DAT":
                data_frame = QRTDataFrame.decode(qr_data)

                # Verify chunk checksum
                expected_crc = compute_crc32(data_frame.payload)
                if expected_crc != data_frame.checksum:
                    print(f"  WARNING: Frame {frame_num}: Chunk {data_frame.sequence} "
                          f"CRC mismatch (expected {data_frame.checksum}, got {expected_crc})")
                    continue

                # Store frame (overwrites duplicates)
                if data_frame.sequence not in data_frames:
                    data_frames[data_frame.sequence] = data_frame
                    if verbose:
                        print(f"  Frame {frame_num}: DAT {data_frame.sequence}/{data_frame.total} "
                              f"({len(data_frame.payload)} bytes)")

            elif frame_type == "END":
                footer = QRTFooter.decode(qr_data)
                if verbose:
                    print(f"  Frame {frame_num}: END - checksum={footer.checksum}")

    cap.release()

    print(f"Processed {processed} frames, decoded {decoded_count} unique QRT frames")

    return header, data_frames, footer


def reassemble_message(
    header: QRTHeader | None,
    data_frames: dict[int, QRTDataFrame],
    footer: QRTFooter | None,
    strict: bool = True
) -> str:
    """
    Reassemble the original message from decoded frames.

    Args:
        header: The header frame (optional in non-strict mode)
        data_frames: Dictionary of sequence -> data frame
        footer: The footer frame (optional in non-strict mode)
        strict: If True, require header/footer and all chunks

    Returns:
        The reassembled message
    """
    if strict and header is None:
        raise ValueError("Missing header frame")

    if strict and footer is None:
        raise ValueError("Missing footer frame")

    # Determine expected chunks
    if header:
        expected_chunks = header.total_chunks
        session_id = header.session_id
    else:
        # Infer from data frames
        if not data_frames:
            raise ValueError("No data frames found")
        first_frame = next(iter(data_frames.values()))
        expected_chunks = first_frame.total
        session_id = first_frame.session_id

    # Check for missing chunks
    missing = []
    for i in range(1, expected_chunks + 1):
        if i not in data_frames:
            missing.append(i)

    if missing:
        print(f"WARNING: Missing {len(missing)} chunks: {missing[:10]}{'...' if len(missing) > 10 else ''}")
        if strict:
            raise ValueError(f"Missing {len(missing)} chunks")

    # Verify session IDs match
    for seq, frame in data_frames.items():
        if frame.session_id != session_id:
            print(f"WARNING: Chunk {seq} has different session ID: {frame.session_id}")

    # Reassemble in order
    chunks = []
    for i in range(1, expected_chunks + 1):
        if i in data_frames:
            chunks.append(data_frames[i].payload)
        else:
            chunks.append("")  # Placeholder for missing chunk

    message = "".join(chunks)

    # Verify final checksum
    expected_checksum = footer.checksum if footer else (header.checksum if header else None)
    if expected_checksum:
        actual_checksum = compute_crc32(message)
        if actual_checksum != expected_checksum:
            print(f"WARNING: Final checksum mismatch!")
            print(f"  Expected: {expected_checksum}")
            print(f"  Got:      {actual_checksum}")
            if strict:
                raise ValueError("Checksum verification failed")
        else:
            print("Checksum verified OK")

    return message


def main():
    parser = argparse.ArgumentParser(
        description="Decode a video of QR codes using QRT protocol"
    )
    parser.add_argument(
        "video",
        type=str,
        help="Path to the video file to decode"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        help="Output file for decoded message (default: print to stdout)"
    )
    parser.add_argument(
        "-s", "--sample-rate",
        type=int,
        default=1,
        help="Process every Nth frame (default: 1, all frames)"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Print detailed progress"
    )
    parser.add_argument(
        "--lenient",
        action="store_true",
        help="Continue even with missing frames or checksum errors"
    )

    args = parser.parse_args()

    print(f"Decoding: {args.video}")
    print("-" * 50)

    try:
        # Process video
        header, data_frames, footer = process_video(
            args.video,
            sample_rate=args.sample_rate,
            verbose=args.verbose
        )

        print("-" * 50)

        # Report status
        if header:
            print(f"Session ID: {header.session_id}")
            print(f"Expected: {header.total_chunks} chunks, {header.total_size} bytes")

        print(f"Received: {len(data_frames)} data frames")

        if header:
            coverage = len(data_frames) / header.total_chunks * 100
            print(f"Coverage: {coverage:.1f}%")

        print("-" * 50)

        # Reassemble
        message = reassemble_message(
            header, data_frames, footer,
            strict=not args.lenient
        )

        print(f"Decoded message length: {len(message)} bytes")
        print("-" * 50)

        # Output
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(message)
            print(f"Message saved to: {args.output}")
        else:
            print("\nDecoded message:")
            print("=" * 50)
            print(message)
            print("=" * 50)

    except ValueError as e:
        print(f"ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
