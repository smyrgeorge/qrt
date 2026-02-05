"""
QRT (QR Transfer) Protocol - Version 1

A protocol for transferring data via QR code sequences displayed as video frames.
Designed for screen-to-camera data transfer in air-gapped environments.

================================================================================
PROTOCOL OVERVIEW
================================================================================

QRT encodes arbitrary text data into a sequence of QR codes. Each QR code
contains a single "frame" of the protocol. A complete transfer consists of:

    1. One HEADER frame (HDR) - Transfer metadata
    2. One or more DATA frames (DAT) - Payload chunks
    3. One FOOTER frame (END) - End marker with verification

================================================================================
FRAME FORMAT
================================================================================

All frames are pipe-delimited (|) strings with the following structure:

    <magic><version>|<type>|<fields...>

Where:
    - magic: "QRT" (protocol identifier)
    - version: Protocol version number (currently 1)
    - type: Frame type (HDR, DAT, or END)
    - fields: Type-specific fields

--------------------------------------------------------------------------------
HEADER FRAME (HDR)
--------------------------------------------------------------------------------

Format: QRT1|HDR|<session_id>|<total_chunks>|<total_size>|<encoding>|<checksum>

Fields:
    session_id   : 8-character hex string uniquely identifying this transfer
    total_chunks : Number of DATA frames to expect (decimal)
    total_size   : Total payload size in bytes (decimal)
    encoding     : Character encoding of payload (e.g., "utf-8")
    checksum     : CRC32 of complete payload (8-char hex)

Example: QRT1|HDR|a3f8b2c1|22|2200|utf-8|8f4e2a1b

--------------------------------------------------------------------------------
DATA FRAME (DAT)
--------------------------------------------------------------------------------

Format: QRT1|DAT|<session_id>|<sequence>|<total>|<checksum>|<payload>

Fields:
    session_id : Same as header (for frame association)
    sequence   : Frame sequence number, 1-indexed, zero-padded to 4 digits
    total      : Total number of data frames, zero-padded to 4 digits
    checksum   : CRC32 of this chunk's payload (8-char hex)
    payload    : The actual data chunk (may contain any characters except used
                 as delimiter in specific implementations)

Example: QRT1|DAT|a3f8b2c1|0001|0022|c7d3e9f2|Lorem ipsum dolor sit amet...

--------------------------------------------------------------------------------
FOOTER FRAME (END)
--------------------------------------------------------------------------------

Format: QRT1|END|<session_id>|<checksum>

Fields:
    session_id : Same as header (for frame association)
    checksum   : CRC32 of complete payload (for final verification)

Example: QRT1|END|a3f8b2c1|8f4e2a1b

================================================================================
PROTOCOL FEATURES
================================================================================

Session Tracking:
    Each transfer has a unique session_id allowing multiple concurrent
    transfers to be distinguished. Receivers can filter frames by session.

Ordering & Reassembly:
    DATA frames include sequence numbers (1 to N) enabling:
    - Out-of-order reception and reassembly
    - Detection of missing frames
    - Duplicate frame filtering

Integrity Verification:
    Two levels of checksums ensure data integrity:
    - Per-chunk CRC32 in each DATA frame (detects individual frame corruption)
    - Full payload CRC32 in HEADER and FOOTER (verifies complete reassembly)

Completeness Detection:
    - HEADER declares expected chunk count
    - FOOTER signals end of transmission
    - Receiver can determine coverage percentage

Forward Compatibility:
    Version number in magic header allows future protocol revisions while
    maintaining backwards compatibility.

================================================================================
TYPICAL TRANSFER FLOW
================================================================================

Sender:
    1. Generate unique session_id
    2. Split payload into chunks of desired size
    3. Compute full payload CRC32
    4. Emit HEADER frame
    5. Emit DATA frames (1 to N) with per-chunk CRC32
    6. Emit FOOTER frame

Receiver:
    1. Scan frames, filtering by protocol magic "QRT1"
    2. Parse HEADER to learn expected chunks and session_id
    3. Collect DATA frames, verify per-chunk CRC32, deduplicate
    4. Detect FOOTER to confirm transmission complete
    5. Reassemble payload in sequence order
    6. Verify full payload CRC32

================================================================================
LIMITATIONS
================================================================================

- Maximum 9999 chunks per transfer (4-digit sequence numbers)
- Payload delimiter (|) should not appear in raw form in payload
- Text-based protocol; binary data should be base64 encoded
- No built-in encryption (implement at application layer if needed)
- No retransmission mechanism (receiver must request resend externally)

================================================================================
"""

import uuid
import zlib
from dataclasses import dataclass

# Protocol constants
PROTOCOL_MAGIC = "QRT"
PROTOCOL_VERSION = 1
FIELD_SEPARATOR = "|"


def compute_crc32(data: str) -> str:
    """Compute CRC32 checksum and return as 8-char hex string."""
    crc = zlib.crc32(data.encode("utf-8")) & 0xFFFFFFFF
    return f"{crc:08x}"


def generate_session_id() -> str:
    """Generate a unique 8-character session ID."""
    return uuid.uuid4().hex[:8]


def parse_frame_type(data: str) -> str | None:
    """Parse and return the frame type (HDR, DAT, END) or None if invalid."""
    if not data.startswith(f"{PROTOCOL_MAGIC}{PROTOCOL_VERSION}{FIELD_SEPARATOR}"):
        return None
    parts = data.split(FIELD_SEPARATOR)
    if len(parts) < 2:
        return None
    return parts[1]


@dataclass
class QRTHeader:
    """Header frame containing transfer metadata."""
    session_id: str
    total_chunks: int
    total_size: int
    encoding: str
    checksum: str  # CRC32 of full payload
    channels: int = 1  # Number of parallel streams (for multi-stream mode)

    def encode(self) -> str:
        """Encode header frame to string."""
        return FIELD_SEPARATOR.join([
            f"{PROTOCOL_MAGIC}{PROTOCOL_VERSION}",
            "HDR",
            self.session_id,
            str(self.total_chunks),
            str(self.total_size),
            self.encoding,
            self.checksum,
            str(self.channels),
        ])

    @staticmethod
    def decode(data: str) -> "QRTHeader":
        """Decode header frame from string."""
        parts = data.split(FIELD_SEPARATOR)
        # Support both old (7 fields) and new (8 fields) format
        channels = int(parts[7]) if len(parts) > 7 else 1
        return QRTHeader(
            session_id=parts[2],
            total_chunks=int(parts[3]),
            total_size=int(parts[4]),
            encoding=parts[5],
            checksum=parts[6],
            channels=channels,
        )


@dataclass
class QRTDataFrame:
    """Data frame containing a chunk of the payload."""
    session_id: str
    sequence: int  # 1-indexed
    total: int
    checksum: str  # CRC32 of this chunk
    payload: str

    def encode(self) -> str:
        """Encode data frame to string."""
        return FIELD_SEPARATOR.join([
            f"{PROTOCOL_MAGIC}{PROTOCOL_VERSION}",
            "DAT",
            self.session_id,
            f"{self.sequence:04d}",
            f"{self.total:04d}",
            self.checksum,
            self.payload,
        ])

    @staticmethod
    def decode(data: str) -> "QRTDataFrame":
        """Decode data frame from string."""
        parts = data.split(FIELD_SEPARATOR, 6)  # Limit splits to preserve payload
        return QRTDataFrame(
            session_id=parts[2],
            sequence=int(parts[3]),
            total=int(parts[4]),
            checksum=parts[5],
            payload=parts[6],
        )


@dataclass
class QRTFooter:
    """Footer frame marking end of transfer."""
    session_id: str
    checksum: str  # CRC32 of full payload (for verification)

    def encode(self) -> str:
        """Encode footer frame to string."""
        return FIELD_SEPARATOR.join([
            f"{PROTOCOL_MAGIC}{PROTOCOL_VERSION}",
            "END",
            self.session_id,
            self.checksum,
        ])

    @staticmethod
    def decode(data: str) -> "QRTFooter":
        """Decode footer frame from string."""
        parts = data.split(FIELD_SEPARATOR)
        return QRTFooter(
            session_id=parts[2],
            checksum=parts[3],
        )
