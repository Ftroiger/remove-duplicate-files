#!/usr/bin/env python3
"""
Duplicate Image Finder & Cleaner
=================================
A professional-grade script to find and remove duplicate images using
both cryptographic (MD5) and perceptual (pHash) hashing algorithms.

Features:
- MD5 hashing for exact duplicates
- Perceptual hashing (pHash) for visually similar images
- Parallel processing using ProcessPoolExecutor
- Dry-run mode for safe previewing
- Quarantine system instead of permanent deletion
- Comprehensive logging

Author: Senior Software Engineer
Version: 1.0.0
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

# Third-party imports
try:
    import imagehash
    from PIL import Image
    from tqdm import tqdm
except ImportError as e:
    print(f"Error: Missing dependency - {e}")
    print("Please install requirements: pip install -r requirements.txt")
    sys.exit(1)


# =============================================================================
# CONFIGURATION & CONSTANTS
# =============================================================================

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', 
    '.tiff', '.tif', '.webp', '.ico', '.heic'
})

DEFAULT_QUARANTINE_FOLDER: str = "_quarantine"
DEFAULT_PHASH_THRESHOLD: int = 10  # Hamming distance threshold for similarity
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(message)s"
LOG_DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"


class DuplicateType(Enum):
    """Classification of duplicate detection method."""
    EXACT = "exact"      # MD5 match
    SIMILAR = "similar"  # pHash match


# =============================================================================
# DATA CLASSES
# =============================================================================

@dataclass
class ImageInfo:
    """Container for image metadata and hashes."""
    path: Path
    size_bytes: int
    md5_hash: Optional[str] = None
    phash: Optional[imagehash.ImageHash] = None
    error: Optional[str] = None
    
    @property
    def is_valid(self) -> bool:
        """Check if image was processed successfully."""
        return self.error is None and self.md5_hash is not None


@dataclass
class DuplicateGroup:
    """Represents a group of duplicate images."""
    original: Path
    duplicates: list[tuple[Path, DuplicateType]] = field(default_factory=list)
    
    @property
    def total_duplicates(self) -> int:
        return len(self.duplicates)


@dataclass
class ProcessingStats:
    """Statistics for the duplicate finding process."""
    total_files: int = 0
    processed_files: int = 0
    failed_files: int = 0
    exact_duplicates: int = 0
    similar_duplicates: int = 0
    bytes_recoverable: int = 0
    files_quarantined: int = 0
    
    def summary(self) -> str:
        """Generate a human-readable summary."""
        return (
            f"\n{'='*60}\n"
            f"PROCESSING SUMMARY\n"
            f"{'='*60}\n"
            f"Total files scanned:     {self.total_files:,}\n"
            f"Successfully processed:  {self.processed_files:,}\n"
            f"Failed to process:       {self.failed_files:,}\n"
            f"Exact duplicates found:  {self.exact_duplicates:,}\n"
            f"Similar images found:    {self.similar_duplicates:,}\n"
            f"Space recoverable:       {self._format_bytes(self.bytes_recoverable)}\n"
            f"Files quarantined:       {self.files_quarantined:,}\n"
            f"{'='*60}\n"
        )
    
    @staticmethod
    def _format_bytes(size: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{size:.2f} PB"


# =============================================================================
# LOGGING SETUP
# =============================================================================

def setup_logging(
    log_level: int = logging.INFO,
    log_file: Optional[Path] = None
) -> logging.Logger:
    """
    Configure and return the application logger.
    
    Args:
        log_level: Logging level (e.g., logging.INFO, logging.DEBUG)
        log_file: Optional path to write logs to file
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("DuplicateFinder")
    logger.setLevel(log_level)
    logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_formatter = logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # File handler (optional)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(log_level)
        file_handler.setFormatter(console_formatter)
        logger.addHandler(file_handler)
    
    return logger


# =============================================================================
# HASHING FUNCTIONS
# =============================================================================

def compute_md5(file_path: Path, chunk_size: int = 65536) -> str:
    """
    Compute MD5 hash of a file using chunked reading for memory efficiency.
    
    Args:
        file_path: Path to the file
        chunk_size: Size of chunks to read (default 64KB)
    
    Returns:
        Hexadecimal MD5 hash string
    """
    hasher = hashlib.md5()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(chunk_size), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_phash(file_path: Path, hash_size: int = 16) -> imagehash.ImageHash:
    """
    Compute perceptual hash (pHash) of an image.
    
    pHash is robust against:
    - Resizing
    - Minor color adjustments
    - Format changes
    - Small modifications
    
    Args:
        file_path: Path to the image file
        hash_size: Size of the hash (larger = more precise)
    
    Returns:
        ImageHash object for comparison
    """
    with Image.open(file_path) as img:
        # Convert to RGB to handle various formats consistently
        if img.mode not in ('RGB', 'L'):
            img = img.convert('RGB')
        return imagehash.phash(img, hash_size=hash_size)


def process_single_image(file_path: Path) -> ImageInfo:
    """
    Process a single image file and compute its hashes.
    
    This function is designed to be called in parallel by ProcessPoolExecutor.
    
    Args:
        file_path: Path to the image file
    
    Returns:
        ImageInfo object with computed hashes or error information
    """
    try:
        size_bytes = file_path.stat().st_size
        md5_hash = compute_md5(file_path)
        phash = compute_phash(file_path)
        
        return ImageInfo(
            path=file_path,
            size_bytes=size_bytes,
            md5_hash=md5_hash,
            phash=phash
        )
    except PermissionError:
        return ImageInfo(
            path=file_path,
            size_bytes=0,
            error=f"Permission denied: {file_path}"
        )
    except Exception as e:
        return ImageInfo(
            path=file_path,
            size_bytes=0,
            error=f"Error processing {file_path}: {str(e)}"
        )


# =============================================================================
# DUPLICATE FINDER CLASS
# =============================================================================

class DuplicateFinder:
    """
    Main class for finding and managing duplicate images.
    
    Attributes:
        source_folder: Path to scan for images
        quarantine_folder: Path to move duplicates
        phash_threshold: Maximum Hamming distance for similarity
        dry_run: If True, only report without making changes
        max_workers: Number of parallel workers
    """
    
    def __init__(
        self,
        source_folder: Path,
        quarantine_folder: Optional[Path] = None,
        phash_threshold: int = DEFAULT_PHASH_THRESHOLD,
        dry_run: bool = True,
        max_workers: Optional[int] = None,
        log_file: Optional[Path] = None,
        verbose: bool = False
    ) -> None:
        """
        Initialize the DuplicateFinder.
        
        Args:
            source_folder: Directory containing images to scan
            quarantine_folder: Directory for quarantined duplicates
            phash_threshold: Hamming distance threshold (0-64, lower = stricter)
            dry_run: Simulation mode - no files will be moved
            max_workers: CPU cores to use (None = all available)
            log_file: Optional file path for logging
            verbose: Enable debug logging
        """
        self.source_folder = Path(source_folder).resolve()
        self.quarantine_folder = (
            Path(quarantine_folder).resolve() 
            if quarantine_folder 
            else self.source_folder / DEFAULT_QUARANTINE_FOLDER
        )
        self.phash_threshold = phash_threshold
        self.dry_run = dry_run
        self.max_workers = max_workers or os.cpu_count()
        
        # Setup logging
        log_level = logging.DEBUG if verbose else logging.INFO
        self.logger = setup_logging(log_level, log_file)
        
        # Statistics
        self.stats = ProcessingStats()
        
        # Storage for processed images
        self._image_data: list[ImageInfo] = []
        self._md5_groups: dict[str, list[ImageInfo]] = {}
        self._duplicate_groups: list[DuplicateGroup] = []
        
        # Validation
        self._validate_configuration()
    
    def _validate_configuration(self) -> None:
        """Validate the configuration and source folder."""
        if not self.source_folder.exists():
            raise FileNotFoundError(f"Source folder not found: {self.source_folder}")
        
        if not self.source_folder.is_dir():
            raise NotADirectoryError(f"Source path is not a directory: {self.source_folder}")
        
        if self.phash_threshold < 0 or self.phash_threshold > 64:
            raise ValueError(f"pHash threshold must be 0-64, got: {self.phash_threshold}")
        
        self.logger.info(f"Source folder: {self.source_folder}")
        self.logger.info(f"Quarantine folder: {self.quarantine_folder}")
        self.logger.info(f"pHash threshold: {self.phash_threshold}")
        self.logger.info(f"Dry run mode: {'ENABLED' if self.dry_run else 'DISABLED'}")
        self.logger.info(f"Workers: {self.max_workers}")
    
    def _discover_images(self) -> list[Path]:
        """
        Recursively discover all image files in the source folder.
        
        Returns:
            List of paths to image files
        """
        self.logger.info("Discovering image files...")
        
        image_files: list[Path] = []
        
        for file_path in self.source_folder.rglob('*'):
            # Skip quarantine folder
            if self.quarantine_folder in file_path.parents or file_path == self.quarantine_folder:
                continue
            
            if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                image_files.append(file_path)
        
        self.stats.total_files = len(image_files)
        self.logger.info(f"Found {self.stats.total_files:,} image files")
        
        return image_files
    
    def _compute_hashes_parallel(self, image_files: list[Path]) -> None:
        """
        Compute hashes for all images using parallel processing.
        
        Args:
            image_files: List of image file paths
        """
        self.logger.info(f"Computing hashes using {self.max_workers} workers...")
        
        with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_path = {
                executor.submit(process_single_image, path): path 
                for path in image_files
            }
            
            # Process results with progress bar
            with tqdm(
                total=len(image_files),
                desc="Processing images",
                unit="file",
                ncols=80
            ) as pbar:
                for future in as_completed(future_to_path):
                    result = future.result()
                    
                    if result.is_valid:
                        self._image_data.append(result)
                        self.stats.processed_files += 1
                    else:
                        self.logger.warning(result.error)
                        self.stats.failed_files += 1
                    
                    pbar.update(1)
        
        self.logger.info(f"Successfully processed {self.stats.processed_files:,} images")
        if self.stats.failed_files > 0:
            self.logger.warning(f"Failed to process {self.stats.failed_files:,} images")
    
    def _group_by_md5(self) -> None:
        """Group images by their MD5 hash to find exact duplicates."""
        self.logger.info("Grouping images by MD5 hash...")
        
        self._md5_groups.clear()
        
        for img_info in self._image_data:
            if img_info.md5_hash:
                if img_info.md5_hash not in self._md5_groups:
                    self._md5_groups[img_info.md5_hash] = []
                self._md5_groups[img_info.md5_hash].append(img_info)
        
        # Count exact duplicates
        exact_dup_count = sum(
            len(group) - 1 
            for group in self._md5_groups.values() 
            if len(group) > 1
        )
        self.logger.info(f"Found {exact_dup_count:,} exact duplicates (MD5 match)")
    
    def _find_similar_images(self) -> None:
        """Find visually similar images using perceptual hashing."""
        self.logger.info(f"Finding similar images (threshold: {self.phash_threshold})...")
        
        # Get unique images (one per MD5 group)
        unique_images: list[ImageInfo] = []
        seen_md5: set[str] = set()
        
        for img_info in self._image_data:
            if img_info.md5_hash and img_info.md5_hash not in seen_md5:
                unique_images.append(img_info)
                seen_md5.add(img_info.md5_hash)
        
        # Compare pHashes
        similar_groups: list[set[int]] = []
        processed: set[int] = set()
        
        self.logger.info(f"Comparing {len(unique_images):,} unique images...")
        
        for i, img1 in enumerate(tqdm(unique_images, desc="Comparing pHashes", ncols=80)):
            if i in processed or img1.phash is None:
                continue
            
            current_group: set[int] = {i}
            
            for j, img2 in enumerate(unique_images[i + 1:], start=i + 1):
                if j in processed or img2.phash is None:
                    continue
                
                # Calculate Hamming distance
                distance = img1.phash - img2.phash
                
                if distance <= self.phash_threshold:
                    current_group.add(j)
                    processed.add(j)
            
            if len(current_group) > 1:
                similar_groups.append(current_group)
                processed.add(i)
        
        # Build duplicate groups
        self._duplicate_groups.clear()
        
        for group_indices in similar_groups:
            indices_list = sorted(group_indices)
            
            # Original = largest file (usually best quality)
            group_images = [unique_images[i] for i in indices_list]
            group_images.sort(key=lambda x: x.size_bytes, reverse=True)
            
            original = group_images[0]
            dup_group = DuplicateGroup(original=original.path)
            
            for img_info in group_images[1:]:
                # Check if it's an exact match or just similar
                dup_type = (
                    DuplicateType.EXACT 
                    if img_info.md5_hash == original.md5_hash 
                    else DuplicateType.SIMILAR
                )
                dup_group.duplicates.append((img_info.path, dup_type))
                self.stats.bytes_recoverable += img_info.size_bytes
                
                if dup_type == DuplicateType.EXACT:
                    self.stats.exact_duplicates += 1
                else:
                    self.stats.similar_duplicates += 1
            
            self._duplicate_groups.append(dup_group)
        
        # Also add pure MD5 duplicates not caught by pHash
        for md5_hash, group in self._md5_groups.items():
            if len(group) > 1:
                # Check if already in a similar group
                group_paths = {img.path for img in group}
                already_grouped = any(
                    dg.original in group_paths or 
                    any(dup[0] in group_paths for dup in dg.duplicates)
                    for dg in self._duplicate_groups
                )
                
                if not already_grouped:
                    group.sort(key=lambda x: x.size_bytes, reverse=True)
                    dup_group = DuplicateGroup(original=group[0].path)
                    
                    for img_info in group[1:]:
                        dup_group.duplicates.append((img_info.path, DuplicateType.EXACT))
                        self.stats.bytes_recoverable += img_info.size_bytes
                        self.stats.exact_duplicates += 1
                    
                    self._duplicate_groups.append(dup_group)
        
        self.logger.info(
            f"Total duplicates: {self.stats.exact_duplicates + self.stats.similar_duplicates:,} "
            f"({self.stats.exact_duplicates:,} exact, {self.stats.similar_duplicates:,} similar)"
        )
    
    def _quarantine_duplicates(self) -> None:
        """Move duplicate files to quarantine folder."""
        if self.dry_run:
            self.logger.info("DRY RUN - No files will be moved")
            self._report_duplicates()
            return
        
        # Create quarantine folder
        self.quarantine_folder.mkdir(parents=True, exist_ok=True)
        
        # Create timestamped subfolder
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_folder = self.quarantine_folder / f"session_{timestamp}"
        session_folder.mkdir(parents=True, exist_ok=True)
        
        self.logger.info(f"Moving duplicates to: {session_folder}")
        
        for dup_group in self._duplicate_groups:
            for dup_path, dup_type in dup_group.duplicates:
                try:
                    # Preserve relative path structure
                    relative_path = dup_path.relative_to(self.source_folder)
                    dest_path = session_folder / relative_path
                    
                    # Create parent directories
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Handle filename conflicts
                    if dest_path.exists():
                        base = dest_path.stem
                        suffix = dest_path.suffix
                        counter = 1
                        while dest_path.exists():
                            dest_path = dest_path.parent / f"{base}_{counter}{suffix}"
                            counter += 1
                    
                    # Move file
                    shutil.move(str(dup_path), str(dest_path))
                    self.stats.files_quarantined += 1
                    
                    self.logger.debug(f"Quarantined: {dup_path.name} -> {dest_path}")
                    
                except Exception as e:
                    self.logger.error(f"Failed to quarantine {dup_path}: {e}")
        
        self.logger.info(f"Quarantined {self.stats.files_quarantined:,} files")
        
        # Save manifest
        self._save_manifest(session_folder)
    
    def _report_duplicates(self) -> None:
        """Print detailed report of found duplicates."""
        if not self._duplicate_groups:
            self.logger.info("No duplicates found!")
            return
        
        self.logger.info("\n" + "="*60)
        self.logger.info("DUPLICATE REPORT (DRY RUN)")
        self.logger.info("="*60)
        
        for i, dup_group in enumerate(self._duplicate_groups, 1):
            self.logger.info(f"\nGroup {i}:")
            self.logger.info(f"  [KEEP] {dup_group.original}")
            
            for dup_path, dup_type in dup_group.duplicates:
                type_label = "EXACT" if dup_type == DuplicateType.EXACT else "SIMILAR"
                self.logger.info(f"  [DELETE - {type_label}] {dup_path}")
    
    def _save_manifest(self, session_folder: Path) -> None:
        """Save a manifest file with quarantine details."""
        manifest_path = session_folder / "manifest.txt"
        
        with open(manifest_path, 'w', encoding='utf-8') as f:
            f.write(f"Duplicate Image Quarantine Manifest\n")
            f.write(f"Generated: {datetime.now().isoformat()}\n")
            f.write(f"Source: {self.source_folder}\n")
            f.write(f"pHash Threshold: {self.phash_threshold}\n")
            f.write(f"{'='*60}\n\n")
            
            for i, dup_group in enumerate(self._duplicate_groups, 1):
                f.write(f"Group {i}:\n")
                f.write(f"  Original (kept): {dup_group.original}\n")
                
                for dup_path, dup_type in dup_group.duplicates:
                    f.write(f"  Quarantined ({dup_type.value}): {dup_path}\n")
                
                f.write("\n")
        
        self.logger.info(f"Manifest saved: {manifest_path}")
    
    def run(self) -> ProcessingStats:
        """
        Execute the duplicate finding and cleaning process.
        
        Returns:
            ProcessingStats with results summary
        """
        self.logger.info("Starting duplicate image finder...")
        start_time = datetime.now()
        
        try:
            # Step 1: Discover images
            image_files = self._discover_images()
            
            if not image_files:
                self.logger.warning("No image files found in the source folder")
                return self.stats
            
            # Step 2: Compute hashes in parallel
            self._compute_hashes_parallel(image_files)
            
            # Step 3: Group by MD5
            self._group_by_md5()
            
            # Step 4: Find similar images
            self._find_similar_images()
            
            # Step 5: Quarantine duplicates
            self._quarantine_duplicates()
            
        except KeyboardInterrupt:
            self.logger.warning("Process interrupted by user")
        except Exception as e:
            self.logger.exception(f"Unexpected error: {e}")
            raise
        finally:
            elapsed = datetime.now() - start_time
            self.logger.info(f"Process completed in {elapsed}")
            self.logger.info(self.stats.summary())
        
        return self.stats


# =============================================================================
# CLI INTERFACE
# =============================================================================

def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Find and remove duplicate images using MD5 and perceptual hashing.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry run (safe preview)
  python duplicate_finder.py /path/to/images
  
  # Actually move duplicates to quarantine
  python duplicate_finder.py /path/to/images --execute
  
  # Custom threshold (stricter similarity)
  python duplicate_finder.py /path/to/images --threshold 5
  
  # Verbose output with log file
  python duplicate_finder.py /path/to/images -v --log-file duplicates.log
        """
    )
    
    parser.add_argument(
        "source",
        type=Path,
        help="Source folder containing images to scan"
    )
    
    parser.add_argument(
        "-q", "--quarantine",
        type=Path,
        default=None,
        help="Quarantine folder for duplicates (default: source/_quarantine)"
    )
    
    parser.add_argument(
        "-t", "--threshold",
        type=int,
        default=DEFAULT_PHASH_THRESHOLD,
        help=f"pHash similarity threshold (0-64, lower=stricter, default: {DEFAULT_PHASH_THRESHOLD})"
    )
    
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=None,
        help="Number of parallel workers (default: all CPU cores)"
    )
    
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually move files (default: dry-run mode)"
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose/debug output"
    )
    
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Path to log file"
    )
    
    return parser.parse_args()


def main() -> int:
    """Main entry point."""
    args = parse_arguments()
    
    try:
        finder = DuplicateFinder(
            source_folder=args.source,
            quarantine_folder=args.quarantine,
            phash_threshold=args.threshold,
            dry_run=not args.execute,
            max_workers=args.workers,
            log_file=args.log_file,
            verbose=args.verbose
        )
        
        stats = finder.run()
        
        # Return non-zero if duplicates found (useful for scripting)
        return 0 if stats.exact_duplicates + stats.similar_duplicates == 0 else 1
        
    except (FileNotFoundError, NotADirectoryError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    # Required for Windows multiprocessing
    sys.exit(main())
