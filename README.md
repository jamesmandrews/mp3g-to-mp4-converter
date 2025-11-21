# MP3+G to Video Converter

Converts MP3+G karaoke files (zipped MP3 + CDG) into standard MP4 video files.

## Requirements

- Python 3.10+
- FFmpeg (must be in PATH)

## Setup

1. Create the input directory:
   ```
   mkdir mp3g
   ```

2. Create the output directory:
   ```
   mkdir output
   ```

3. Place your MP3+G zip files in `mp3g/` (can be organized in subfolders)

## Usage

```bash
python convert_mp3g.py
```

The script will:
- Scan `mp3g/` recursively for zip files
- Extract each zip to a temp directory
- Convert MP3+CDG to MP4 video
- Save output to `output/`
- Skip files that already exist in output

## Configuration

Edit the top of `convert_mp3g.py` to adjust settings:

```python
PADDING_DURATION = 2.0    # Seconds of black frames before and after video
FADE_DURATION = 0.5       # Seconds for fade in/out effect
MAX_WORKERS = 4           # Number of parallel conversions
VIDEO_FORMAT = "mp4"      # Output format
```

## Output Format

- **Video**: H.264 (Main profile), 576x432, YUV 4:2:0
- **Audio**: AAC, 192kbps
- **Container**: MP4 with faststart for streaming

## Video Structure

```
[black padding] → [fade in] → [content] → [fade out] → [black padding]
     2.0s           0.5s                      0.5s          2.0s
```

## License

MIT
