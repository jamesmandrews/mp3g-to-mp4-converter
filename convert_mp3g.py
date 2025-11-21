#!/usr/bin/env python3
"""
MP3+G to Video Converter

Scans a directory for zip files containing MP3+G (karaoke) files,
extracts them, and converts them to video files using ffmpeg.
"""

import os
import sys
import zipfile
import tempfile
import subprocess
import shutil
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

# =============================================================================
# CONFIGURATION - Adjust these values as needed
# =============================================================================
PADDING_DURATION = 2.0    # Seconds of black frames before and after video
FADE_DURATION = 0.5       # Seconds for fade in/out effect
MAX_WORKERS = 4           # Number of parallel conversions
VIDEO_FORMAT = "mp4"      # Output format
# =============================================================================


def find_zip_files(source_dir: Path) -> list[Path]:
    """Find all zip files in source directory and subdirectories."""
    zip_files = []
    for root, dirs, files in os.walk(source_dir):
        for file in files:
            if file.lower().endswith('.zip'):
                zip_files.append(Path(root) / file)
    return zip_files


def get_audio_duration(mp3_path: Path) -> float:
    """Get duration of audio file in seconds using ffprobe."""
    cmd = [
        'ffprobe',
        '-v', 'quiet',
        '-print_format', 'json',
        '-show_format',
        str(mp3_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        data = json.loads(result.stdout)
        return float(data['format']['duration'])
    return 0.0


def extract_and_convert(zip_path: Path, output_dir: Path, video_format: str = "mp4") -> tuple[bool, str]:
    """
    Extract a zip file and convert MP3+CDG to video.

    Returns:
        tuple: (success: bool, message: str)
    """
    # Create output filename based on zip name
    output_name = zip_path.stem + f".{video_format}"
    output_path = output_dir / output_name

    # Skip if output already exists
    if output_path.exists():
        return True, f"Skipped (exists): {output_name}"

    # Create temp directory for extraction
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        try:
            # Extract zip file
            with zipfile.ZipFile(zip_path, 'r') as zf:
                zf.extractall(temp_path)

            # Find MP3 and CDG files
            mp3_file = None
            cdg_file = None

            for file in temp_path.iterdir():
                if file.suffix.lower() == '.mp3':
                    mp3_file = file
                elif file.suffix.lower() == '.cdg':
                    cdg_file = file

            if not mp3_file:
                return False, f"No MP3 found in: {zip_path.name}"
            if not cdg_file:
                return False, f"No CDG found in: {zip_path.name}"

            # Get audio duration for fade timing
            duration = get_audio_duration(mp3_file)
            if duration <= 0:
                return False, f"Could not determine duration: {zip_path.name}"

            # Calculate fade out start time (relative to padded video)
            # Video structure: [PADDING][content with fades][PADDING]
            # Fade in starts at PADDING_DURATION
            # Fade out starts at PADDING_DURATION + duration - FADE_DURATION
            fade_out_start = PADDING_DURATION + duration - FADE_DURATION

            # Build video filter chain
            video_filters = [
                'scale=576:432:flags=neighbor',  # Upscale with nearest neighbor
                f'tpad=start_duration={PADDING_DURATION}:start_mode=add:color=black',  # Black padding at start
                f'tpad=stop_duration={PADDING_DURATION}:stop_mode=add:color=black',    # Black padding at end
                f'fade=t=in:st={PADDING_DURATION}:d={FADE_DURATION}',                  # Fade in after padding
                f'fade=t=out:st={fade_out_start}:d={FADE_DURATION}',                   # Fade out before end padding
            ]

            # Build audio filter chain
            # adelay adds silence at start (in milliseconds)
            # apad adds silence at end
            audio_filters = [
                f'adelay={int(PADDING_DURATION * 1000)}|{int(PADDING_DURATION * 1000)}',  # Delay audio (L|R channels)
                f'apad=pad_dur={PADDING_DURATION}',                                        # Pad silence at end
                f'afade=t=in:st={PADDING_DURATION}:d={FADE_DURATION}',                    # Audio fade in
                f'afade=t=out:st={fade_out_start}:d={FADE_DURATION}',                     # Audio fade out
            ]

            # Convert using ffmpeg
            cmd = [
                'ffmpeg',
                '-y',  # Overwrite output
                '-i', str(cdg_file),  # CDG as video input
                '-i', str(mp3_file),  # MP3 as audio input
                '-vf', ','.join(video_filters),
                '-af', ','.join(audio_filters),
                '-c:v', 'libx264',  # Video codec
                '-profile:v', 'main',  # Use Main profile for compatibility
                '-pix_fmt', 'yuv420p',  # Force YUV 4:2:0 for wide compatibility
                '-preset', 'medium',  # Encoding speed/quality tradeoff
                '-crf', '23',  # Quality (lower = better, 23 is default)
                '-c:a', 'aac',  # Audio codec
                '-b:a', '192k',  # Audio bitrate
                '-movflags', '+faststart',  # Enable streaming
                str(output_path)
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )

            if result.returncode != 0:
                return False, f"FFmpeg error for {zip_path.name}: {result.stderr[-500:]}"

            return True, f"Converted: {output_name}"

        except zipfile.BadZipFile:
            return False, f"Bad zip file: {zip_path.name}"
        except subprocess.TimeoutExpired:
            return False, f"Timeout converting: {zip_path.name}"
        except Exception as e:
            return False, f"Error with {zip_path.name}: {str(e)}"


def main():
    # Configuration
    script_dir = Path(__file__).parent
    source_dir = script_dir / "mp3g"
    output_dir = script_dir / "output"

    # Validate source directory
    if not source_dir.exists():
        print(f"Error: Source directory not found: {source_dir}")
        sys.exit(1)

    # Create output directory
    output_dir.mkdir(exist_ok=True)

    # Find all zip files
    print(f"Scanning {source_dir} for zip files...")
    zip_files = find_zip_files(source_dir)

    if not zip_files:
        print("No zip files found.")
        sys.exit(0)

    print(f"Found {len(zip_files)} zip files to process.")
    print(f"Output directory: {output_dir}")
    print(f"Settings: {PADDING_DURATION}s padding, {FADE_DURATION}s fade")
    print("-" * 60)

    # Process files
    success_count = 0
    error_count = 0
    skipped_count = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(extract_and_convert, zf, output_dir, VIDEO_FORMAT): zf
            for zf in zip_files
        }

        for future in as_completed(futures):
            success, message = future.result()
            print(message)

            if "Skipped" in message:
                skipped_count += 1
            elif success:
                success_count += 1
            else:
                error_count += 1

    # Summary
    print("-" * 60)
    print(f"Complete! Converted: {success_count}, Skipped: {skipped_count}, Errors: {error_count}")


if __name__ == "__main__":
    main()
