#!/usr/bin/env python3
"""
Real-time QR Code Video Decoder

This script captures video from a camera (including iPhone via Continuity Camera)
and decodes QRT protocol frames in real-time.
"""

import argparse
import sys
import time

import cv2
from pyzbar import pyzbar

from protocol import (
    QRTDataFrame,
    QRTFooter,
    QRTHeader,
    compute_crc32,
    parse_frame_type,
)


def list_cameras(max_cameras: int = 10) -> list[tuple[int, str]]:
    """List available cameras."""
    cameras = []
    for i in range(max_cameras):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            # Try to get camera name (not always available)
            backend = cap.getBackendName()
            cameras.append((i, f"Camera {i} ({backend})"))
            cap.release()
    return cameras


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
            decoded_data.append((data, qr.polygon))
        except UnicodeDecodeError:
            continue

    return decoded_data


def draw_qr_overlay(frame, polygon, text: str, color: tuple = (0, 255, 0)):
    """Draw QR code bounding box and text on frame."""
    if polygon:
        points = [(p.x, p.y) for p in polygon]
        for i in range(len(points)):
            cv2.line(frame, points[i], points[(i + 1) % len(points)], color, 2)

        # Draw text above QR code
        x = min(p[0] for p in points)
        y = min(p[1] for p in points) - 10
        cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def draw_status(frame, header: QRTHeader | None, data_frames: dict, footer: QRTFooter | None):
    """Draw status overlay on frame."""
    y = 30
    line_height = 25

    def put_text(text, color=(255, 255, 255)):
        nonlocal y
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        y += line_height

    put_text("QRT Real-time Decoder", (0, 255, 255))

    if header:
        put_text(f"Session: {header.session_id}", (0, 255, 0))
        put_text(f"Expected: {header.total_chunks} chunks, {header.total_size} bytes")

        received = len(data_frames)
        coverage = received / header.total_chunks * 100
        put_text(f"Received: {received}/{header.total_chunks} ({coverage:.1f}%)")

        # Progress bar
        bar_width = 300
        bar_height = 20
        filled = int(bar_width * coverage / 100)
        cv2.rectangle(frame, (10, y), (10 + bar_width, y + bar_height), (100, 100, 100), -1)
        cv2.rectangle(frame, (10, y), (10 + filled, y + bar_height), (0, 255, 0), -1)
        cv2.rectangle(frame, (10, y), (10 + bar_width, y + bar_height), (255, 255, 255), 1)
        y += bar_height + 10

        if footer:
            put_text("FOOTER received - Transfer complete!", (0, 255, 0))
    else:
        put_text("Waiting for HEADER frame...", (0, 255, 255))
        put_text(f"Data frames buffered: {len(data_frames)}")

    put_text("Press 'q' to quit, 'r' to reset, 's' to save", (200, 200, 200))


def run_realtime_decoder(camera_index: int, output_file: str | None = None):
    """Run the real-time decoder."""
    cap = cv2.VideoCapture(camera_index)

    if not cap.isOpened():
        print(f"Error: Could not open camera {camera_index}")
        sys.exit(1)

    # Try to set higher resolution
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)

    print(f"Camera opened: {width}x{height} @ {fps:.1f} FPS")
    print("Press 'q' to quit, 'r' to reset session, 's' to save decoded message")

    # Protocol state
    header: QRTHeader | None = None
    footer: QRTFooter | None = None
    data_frames: dict[int, QRTDataFrame] = {}
    seen_raw: set[str] = set()
    last_frame_type: str | None = None
    transfer_complete = False

    window_name = "QRT Real-time Decoder"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Error: Could not read frame")
            break

        # Decode QR codes
        qr_results = decode_qr_from_frame(frame)

        for qr_data, polygon in qr_results:
            # Skip duplicates
            if qr_data in seen_raw:
                draw_qr_overlay(frame, polygon, "DUP", (128, 128, 128))
                continue

            # Parse frame type
            frame_type = parse_frame_type(qr_data)
            if frame_type is None:
                draw_qr_overlay(frame, polygon, "NON-QRT", (0, 0, 255))
                continue

            seen_raw.add(qr_data)
            last_frame_type = frame_type

            if frame_type == "HDR":
                new_header = QRTHeader.decode(qr_data)
                # Check if this is a new session
                if header is None or new_header.session_id != header.session_id:
                    header = new_header
                    data_frames.clear()
                    footer = None
                    transfer_complete = False
                    seen_raw.clear()
                    seen_raw.add(qr_data)
                    print(f"\n[NEW SESSION] {header.session_id}")
                    print(f"  Expecting {header.total_chunks} chunks, {header.total_size} bytes")
                draw_qr_overlay(frame, polygon, f"HDR: {header.session_id}", (255, 255, 0))

            elif frame_type == "DAT":
                data_frame = QRTDataFrame.decode(qr_data)

                # Verify checksum
                expected_crc = compute_crc32(data_frame.payload)
                if expected_crc != data_frame.checksum:
                    draw_qr_overlay(frame, polygon, f"DAT {data_frame.sequence} CRC ERROR", (0, 0, 255))
                    print(f"  [CRC ERROR] Chunk {data_frame.sequence}")
                    continue

                # Store if new
                if data_frame.sequence not in data_frames:
                    data_frames[data_frame.sequence] = data_frame
                    print(f"  [DAT] {data_frame.sequence}/{data_frame.total}")

                draw_qr_overlay(frame, polygon, f"DAT {data_frame.sequence}/{data_frame.total}", (0, 255, 0))

            elif frame_type == "END":
                footer = QRTFooter.decode(qr_data)
                draw_qr_overlay(frame, polygon, f"END: {footer.session_id}", (255, 0, 255))
                print(f"  [END] Transfer complete marker received")

                # Check if we have everything
                if header and len(data_frames) == header.total_chunks:
                    transfer_complete = True
                    print(f"\n*** TRANSFER COMPLETE ***")

        # Draw status overlay
        draw_status(frame, header, data_frames, footer)

        # Show frame
        cv2.imshow(window_name, frame)

        # Handle keyboard input
        key = cv2.waitKey(1) & 0xFF

        if key == ord('q'):
            break

        elif key == ord('r'):
            # Reset session
            header = None
            footer = None
            data_frames.clear()
            seen_raw.clear()
            transfer_complete = False
            print("\n[RESET] Session cleared")

        elif key == ord('s'):
            # Save decoded message
            if not data_frames:
                print("\n[SAVE] No data to save")
            else:
                try:
                    message = reassemble_message(header, data_frames, footer)
                    filename = output_file or f"decoded_{int(time.time())}.txt"
                    with open(filename, "w", encoding="utf-8") as f:
                        f.write(message)
                    print(f"\n[SAVED] Message saved to: {filename}")
                except Exception as e:
                    print(f"\n[SAVE ERROR] {e}")

    cap.release()
    cv2.destroyAllWindows()

    # Final summary
    print("\n" + "=" * 50)
    print("Session Summary")
    print("=" * 50)

    if header:
        print(f"Session ID: {header.session_id}")
        print(f"Expected: {header.total_chunks} chunks")
        print(f"Received: {len(data_frames)} chunks")
        coverage = len(data_frames) / header.total_chunks * 100
        print(f"Coverage: {coverage:.1f}%")

        if transfer_complete or len(data_frames) == header.total_chunks:
            message = reassemble_message(header, data_frames, footer)
            print(f"\nDecoded message ({len(message)} bytes):")
            print("-" * 50)
            print(message[:500] + ("..." if len(message) > 500 else ""))
            print("-" * 50)

            if output_file:
                with open(output_file, "w", encoding="utf-8") as f:
                    f.write(message)
                print(f"\nSaved to: {output_file}")
    else:
        print("No complete session captured")


def reassemble_message(
    header: QRTHeader | None,
    data_frames: dict[int, QRTDataFrame],
    footer: QRTFooter | None,
) -> str:
    """Reassemble message from frames."""
    if header:
        expected_chunks = header.total_chunks
    elif data_frames:
        expected_chunks = max(f.total for f in data_frames.values())
    else:
        return ""

    chunks = []
    for i in range(1, expected_chunks + 1):
        if i in data_frames:
            chunks.append(data_frames[i].payload)
        else:
            chunks.append("")

    message = "".join(chunks)

    # Verify checksum if available
    expected_checksum = footer.checksum if footer else (header.checksum if header else None)
    if expected_checksum:
        actual_checksum = compute_crc32(message)
        if actual_checksum != expected_checksum:
            print(f"WARNING: Checksum mismatch (expected {expected_checksum}, got {actual_checksum})")
        else:
            print("Checksum verified OK")

    return message


def main():
    parser = argparse.ArgumentParser(
        description="Real-time QR code decoder using camera"
    )
    parser.add_argument(
        "-c", "--camera",
        type=int,
        default=None,
        help="Camera index (default: interactive selection)"
    )
    parser.add_argument(
        "-l", "--list",
        action="store_true",
        help="List available cameras and exit"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        help="Output file for decoded message"
    )

    args = parser.parse_args()

    # List cameras
    cameras = list_cameras()

    if not cameras:
        print("Error: No cameras found")
        sys.exit(1)

    if args.list:
        print("Available cameras:")
        for idx, name in cameras:
            print(f"  {idx}: {name}")
        sys.exit(0)

    # Select camera
    if args.camera is not None:
        camera_index = args.camera
    else:
        print("Available cameras:")
        for idx, name in cameras:
            print(f"  {idx}: {name}")
        print()

        if len(cameras) == 1:
            camera_index = cameras[0][0]
            print(f"Using camera {camera_index}")
        else:
            try:
                camera_index = int(input("Select camera index: "))
            except ValueError:
                print("Invalid input")
                sys.exit(1)

    print(f"\nStarting real-time decoder with camera {camera_index}...")
    print("=" * 50)

    run_realtime_decoder(camera_index, args.output)


if __name__ == "__main__":
    main()
