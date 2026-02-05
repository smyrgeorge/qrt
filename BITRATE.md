# QRT Bitrate Analysis & Optimization

This document analyzes the data transfer rates achievable with QR code video streaming and explores optimization
strategies including multi-stream parallel transmission.

## Current Performance Baseline

With the default QRT implementation:

| Metric              | Value          |
|---------------------|----------------|
| Payload transferred | 1,478 bytes    |
| Duration            | ~10 seconds    |
| Throughput          | ~148 bytes/sec |
| Bitrate             | ~1.18 kbps     |

### Default Configuration

- Chunk size: 100 bytes per QR code
- Frame rate: 2 FPS
- Streams: 1 (single QR code)
- Error correction: Medium (15% recovery)

### Efficiency Analysis

```
Theoretical max:    200 bytes/sec (100 bytes × 2 FPS)
Protocol overhead:  ~40 bytes/frame (headers, checksums, metadata)
Actual payload:     ~60 bytes/frame effective
Efficiency:         ~71%
```

## Bottleneck Identification

Four primary factors limit throughput:

| Factor           | Current   | Limitation     | Potential       |
|------------------|-----------|----------------|-----------------|
| Chunk size       | 100 bytes | Conservative   | 2,953 bytes max |
| Frame rate       | 2 FPS     | Very slow      | 30-60 FPS       |
| Streams          | 1         | Single channel | 2-9 parallel    |
| Error correction | Medium    | 15% overhead   | 7% (Low)        |

## QR Code Capacity Reference

QR codes scale from Version 1 (21×21 modules) to Version 40 (177×177 modules). Capacity depends on error correction
level:

- **L (Low)**: ~7% error recovery - maximum capacity
- **M (Medium)**: ~15% error recovery - balanced
- **Q (Quartile)**: ~25% error recovery - good recovery
- **H (High)**: ~30% error recovery - maximum recovery

### Binary Mode Capacity Table

| Version | Modules | Low (L)     | Medium (M)  | Quartile (Q) | High (H)    |
|---------|---------|-------------|-------------|--------------|-------------|
| 5       | 37×37   | 154 bytes   | 122 bytes   | 87 bytes     | 64 bytes    |
| 10      | 57×57   | 652 bytes   | 513 bytes   | 364 bytes    | 288 bytes   |
| 15      | 77×77   | 1,171 bytes | 911 bytes   | 655 bytes    | 509 bytes   |
| 20      | 97×97   | 1,465 bytes | 1,146 bytes | 817 bytes    | 635 bytes   |
| 25      | 117×117 | 1,853 bytes | 1,455 bytes | 1,033 bytes  | 805 bytes   |
| 30      | 137×137 | 2,331 bytes | 1,817 bytes | 1,299 bytes  | 1,003 bytes |
| 40      | 177×177 | 2,953 bytes | 2,331 bytes | 1,663 bytes  | 1,273 bytes |

**Recommended operating point**: Version 15-20 with Medium error correction (500-1,000 bytes) provides good balance
between capacity and scan reliability.

## Modern Device Capabilities

### Camera Specifications (iPhone 12+)

| Capability        | Specification             |
|-------------------|---------------------------|
| Sensor resolution | 12 MP (4032×3024)         |
| Video capture     | 4K @ 24/30/60 FPS         |
| Video capture     | 1080p @ 30/60/120/240 FPS |
| Autofocus         | Phase detection, <0.5s    |
| Low light         | Excellent (Night mode)    |

A 12MP sensor can resolve approximately:

- Single QR: Up to Version 40 easily
- 2×2 grid: Up to Version 30 per code
- 3×3 grid: Up to Version 20 per code
- 4×4 grid: Up to Version 15 per code

### Display Specifications

| Display         | Resolution | Usable Area | Max QR Grid    |
|-----------------|------------|-------------|----------------|
| MacBook Pro 14" | 3024×1964  | ~3000×1900  | 4×3 (12 codes) |
| MacBook Pro 16" | 3456×2234  | ~3400×2200  | 5×3 (15 codes) |
| 4K Monitor      | 3840×2160  | ~3800×2100  | 5×3 (15 codes) |
| 1080p Monitor   | 1920×1080  | ~1900×1000  | 3×2 (6 codes)  |

Each QR code needs minimum ~200×200 pixels for reliable scanning at arm's length.

### Processing Performance

| Component      | Performance                           |
|----------------|---------------------------------------|
| pyzbar decode  | 10-50ms per frame (multiple QR codes) |
| OpenCV capture | 30-60 FPS easily                      |
| QR generation  | <5ms per code                         |
| Video encoding | Real-time at 30 FPS                   |

**Practical limit**: QR detection speed (~20-30 FPS with multiple codes)

## Optimization Strategies

### Strategy 1: Optimize Single Stream

Maximize throughput with a single QR code by increasing chunk size and frame rate.

```
Configuration:
  - Chunk size: 500 bytes (QR Version 15, reliable)
  - Frame rate: 10 FPS
  - Error correction: Medium

Performance:
  - Per-frame payload: 500 bytes
  - Throughput: 5,000 bytes/sec = 40 kbps
  - Improvement: ~34× baseline
```

**Pros**: Simple, reliable, no sync issues
**Cons**: Limited by single-channel capacity

### Strategy 2: Dual Stream (2×1 Grid)

Two QR codes side by side, doubling throughput.

```
┌─────────────────────────────────┐
│  ┌───────────┐  ┌───────────┐  │
│  │           │  │           │  │
│  │   QR 0    │  │   QR 1    │  │
│  │           │  │           │  │
│  └───────────┘  └───────────┘  │
└─────────────────────────────────┘

Configuration:
  - Streams: 2
  - Chunk size: 500 bytes each
  - Frame rate: 10 FPS

Performance:
  - Per-frame payload: 1,000 bytes
  - Throughput: 10,000 bytes/sec = 80 kbps
  - Improvement: ~68× baseline
```

### Strategy 3: Quad Stream (2×2 Grid)

Four QR codes in a grid - recommended balanced configuration.

```
┌────────────────────────────────┐
│  ┌───────────┐  ┌───────────┐  │
│  │   QR 0    │  │   QR 1    │  │
│  └───────────┘  └───────────┘  │
│  ┌───────────┐  ┌───────────┐  │
│  │   QR 2    │  │   QR 3    │  │
│  └───────────┘  └───────────┘  │
└────────────────────────────────┘

Configuration:
  - Streams: 4
  - Chunk size: 500 bytes each
  - Frame rate: 10-15 FPS

Performance:
  - Per-frame payload: 2,000 bytes
  - Throughput: 20,000-30,000 bytes/sec = 160-240 kbps
  - Improvement: ~135-200× baseline
```

**Pros**: Good balance of throughput and reliability
**Cons**: Requires all 4 codes in frame

### Strategy 4: Octa Stream (4×2 Grid)

Eight QR codes for high throughput on large displays.

```
┌───────────────────────────────────────────────────┐
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │  QR 0   │ │  QR 1   │ │  QR 2   │ │  QR 3   │  │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │  QR 4   │ │  QR 5   │ │  QR 6   │ │  QR 7   │  │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘  │
└───────────────────────────────────────────────────┘

Configuration:
  - Streams: 8
  - Chunk size: 500 bytes each
  - Frame rate: 15 FPS

Performance:
  - Per-frame payload: 4,000 bytes
  - Throughput: 60,000 bytes/sec = 480 kbps
  - Improvement: ~400× baseline
```

**Pros**: Very high throughput
**Cons**: Requires large display, careful camera positioning

### Strategy 5: 9-Stream (3×3 Grid)

Nine QR codes in a square grid.

```
┌─────────────────────────────────────────┐
│  ┌─────────┐ ┌─────────┐ ┌─────────┐    │
│  │  QR 0   │ │  QR 1   │ │  QR 2   │    │
│  └─────────┘ └─────────┘ └─────────┘    │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐    │
│  │  QR 3   │ │  QR 4   │ │  QR 5   │    │
│  └─────────┘ └─────────┘ └─────────┘    │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐    │
│  │  QR 6   │ │  QR 7   │ │  QR 8   │    │
│  └─────────┘ └─────────┘ └─────────┘    │
└─────────────────────────────────────────┘

Configuration:
  - Streams: 9
  - Chunk size: 400 bytes each
  - Frame rate: 15 FPS

Performance:
  - Per-frame payload: 3,600 bytes
  - Throughput: 54,000 bytes/sec = 432 kbps
  - Improvement: ~360× baseline
```

**Pros**: Square layout, good camera framing
**Cons**: Requires good resolution display

### Strategy 6: 12-Stream (4×3 Grid)

Twelve QR codes for maximum throughput.

```
┌───────────────────────────────────────────────────┐
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │  QR 0   │ │  QR 1   │ │  QR 2   │ │  QR 3   │  │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │  QR 4   │ │  QR 5   │ │  QR 6   │ │  QR 7   │  │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │  QR 8   │ │  QR 9   │ │  QR 10  │ │  QR 11  │  │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘  │
└───────────────────────────────────────────────────┘

Configuration:
  - Streams: 12
  - Chunk size: 400 bytes each
  - Frame rate: 15 FPS

Performance:
  - Per-frame payload: 4,800 bytes
  - Throughput: 72,000 bytes/sec = 576 kbps
  - Improvement: ~480× baseline
```

**Pros**: Maximum supported throughput
**Cons**: Requires 1080p+ display, good camera positioning

### Strategy 7: Maximum Theoretical

Pushing limits with large QR codes and high frame rate.

```
Configuration:
  - Streams: 12 (4×3 grid)
  - Chunk size: 600 bytes (QR Version 18, Medium ECC)
  - Frame rate: 20 FPS

Performance:
  - Per-frame payload: 7,200 bytes
  - Throughput: 144,000 bytes/sec = 1.15 Mbps
```

**Note**: This is theoretical maximum. Practical limits include detection reliability, processing speed, and
display/camera sync.

## Multi-Stream Protocol Extension

To support multiple parallel streams, the QRT protocol is extended with a channel identifier.

### Extended Data Frame Format

```
QRT1|DAT|<session>|<seq>|<total>|<channel>|<channels>|<crc>|<payload>
                           │        │         │
                           │        │         └── Total channel count
                           │        └──────────── Channel ID (0 to N-1)
                           └───────────────────── Global sequence number
```

### Channel Assignment

Chunks are distributed across channels in round-robin fashion:

```
Chunk 1 → Channel 0
Chunk 2 → Channel 1
Chunk 3 → Channel 2
Chunk 4 → Channel 3
Chunk 5 → Channel 0
...
```

This ensures:

- Even distribution across channels
- Any single missed frame loses data from all channels equally
- Simple reassembly: sort by sequence number, ignore channel

### Frame Synchronization

All channels must display the same "frame number" simultaneously:

```
Frame 0: [Chunk 1, Chunk 2, Chunk 3, Chunk 4]  ← Channels 0-3
Frame 1: [Chunk 5, Chunk 6, Chunk 7, Chunk 8]  ← Channels 0-3
Frame 2: [Chunk 9, Chunk 10, Chunk 11, Chunk 12]
...
```

The decoder uses the sequence number (not channel) for reassembly, making it tolerant of:

- Missing individual QR codes within a frame
- Frames captured out of order
- Partial frame captures

## Practical Recommendations

### For Reliable Transfer (Recommended Starting Point)

```
Streams:          4 (2×2 grid)
Chunk size:       400 bytes
Frame rate:       5 FPS (with frame repeat)
Error correction: Medium
Expected:         8,000 bytes/sec = 64 kbps
```

### For Fast Transfer (Good Conditions)

```
Streams:          4 (2×2 grid)
Chunk size:       500 bytes
Frame rate:       15 FPS
Error correction: Medium
Expected:         30,000 bytes/sec = 240 kbps
```

### For Maximum Speed (Optimal Conditions)

```
Streams:          12 (4×3 grid)
Chunk size:       400 bytes
Frame rate:       15 FPS
Error correction: Medium
Expected:         72,000 bytes/sec = 576 kbps
```

## Real-World Performance Factors

### Factors That Reduce Throughput

1. **Camera motion**: Blur reduces detection rate
2. **Screen glare**: Reflections obscure QR codes
3. **Viewing angle**: Extreme angles distort codes
4. **Distance**: Too far = codes too small to read
5. **Lighting**: Too bright or too dark affects contrast
6. **Processing lag**: CPU-bound detection creates backlog

### Factors That Improve Throughput

1. **Tripod/stable mount**: Eliminates motion blur
2. **Matte screen**: Reduces glare
3. **Direct viewing**: Perpendicular to screen
4. **Optimal distance**: Codes fill 60-80% of frame
5. **Good lighting**: Even, indirect light
6. **Fast CPU**: Enables higher frame rates

## Comparison With Other Transfer Methods

| Method              | Typical Speed | Air-Gap Safe |
|---------------------|---------------|--------------|
| QRT (baseline)      | 1 kbps        | Yes          |
| QRT (optimized)     | 40 kbps       | Yes          |
| QRT (4-stream)      | 160-240 kbps  | Yes          |
| QRT (8-stream)      | 480 kbps      | Yes          |
| QRT (12-stream)     | 600-720 kbps  | Yes          |
| USB 2.0             | 480 Mbps      | No           |
| Bluetooth           | 2-3 Mbps      | No           |
| WiFi Direct         | 250 Mbps      | No           |
| Audio coupling      | 1-10 kbps     | Yes          |
| Visible light (LED) | 10-100 kbps   | Yes          |

QRT with multi-stream provides competitive air-gap transfer rates while being visually verifiable and requiring only
standard hardware (screen + camera).

## Conclusion

By implementing multi-stream parallel QR code transmission, we can improve throughput by **100-500×** over the baseline
implementation:

| Configuration | Throughput | Transfer 1.5KB | Transfer 100KB |
|---------------|------------|----------------|----------------|
| Baseline      | 1.2 kbps   | 10 seconds     | 11 minutes     |
| 1-stream opt  | 40 kbps    | 0.3 seconds    | 20 seconds     |
| 4-stream      | 160 kbps   | 0.08 seconds   | 5 seconds      |
| 8-stream      | 480 kbps   | 0.03 seconds   | 1.7 seconds    |
| 12-stream     | 720 kbps   | 0.02 seconds   | 1.1 seconds    |

The recommended configuration for most use cases is **4-stream (2×2 grid)** with **400-500 byte chunks** at **10-15 FPS
**,
providing a good balance of throughput (~200 kbps) and reliability.

For maximum throughput with good equipment, **8-12 streams** can achieve speeds of **500-700 kbps**.
