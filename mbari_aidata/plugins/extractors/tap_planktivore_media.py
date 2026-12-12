# mbari_aidata, Apache-2.0 license
# Filename: plugins/extractors/tap_planktivore_media.py
# Description: Extracts data from CFE image meta data
import re
from datetime import datetime, timezone
from typing import Optional

import pytz

import pandas as pd
from pathlib import Path

from mbari_aidata.logger import info,debug
from mbari_aidata.plugins.extractors.media_types import MediaType


def extract_media(media_path: Path, max_images: Optional[int] = None, parse_timestamps: bool = True) -> pd.DataFrame:
    """Extracts Planktivore image meta data
    Examples:
        low_mag_cam-1713221040057971-92665779216-379-021-1178-1882-36-36_rawcolor.png
        high_mag_cam-1713221004871098-57486995160-7-002-992-512-32-28_rawcolor.png
        LRAH12_20240415T224601.945383Z_PTVR02LM_1598_128_2108_1476_0_112_452_0_rawcolor
        LRAH12_20240415T224357.652299Z_PTVR02HM_335_1_14_298_0_64_64_0_rawcolor.png
    """

    # Create a dataframe to store the combined data in the media_path column in sorted order
    images_df = pd.DataFrame()
    images_df["media_path"] = []
    allowed_extensions = [".png", ".jpg"]

    # Check if media_path is a txt file containing list of paths
    if media_path.is_file() and media_path.suffix.lower() == '.txt':
        with open(media_path, 'r') as f:
            paths = [line.strip() for line in f if line.strip()]
        images_df["media_path"] = [p for p in paths if
                                   p.startswith("http") or
                                   Path(p).suffix.lower() in [ext.lower() for ext in allowed_extensions]]
    elif media_path.is_dir():
        images_df["media_path"] = [str(file) for file in media_path.rglob("*") if file.suffix.lower() in allowed_extensions]
    elif media_path.is_file() and media_path.suffix.lower() == ".parquet":
        frame = pd.read_parquet(media_path)
        if "filename" not in frame.columns:
            raise ValueError(f"{media_path} is missing required column 'filename'")
        images_df["media_path"] = [
            str(name)
            for name in frame["filename"].tolist()
            if Path(str(name)).suffix.lower() in allowed_extensions
        ]
    elif media_path.is_file():
        images_df["media_path"] = [str(media_path)]
        # Keep only if it has acceptable extension
        images_df = images_df[images_df["media_path"].str.endswith(tuple(allowed_extensions))]

    images_df = images_df.sort_values(by="media_path").reset_index(drop=True)

    if max_images and max_images > 0:
        images_df = images_df.iloc[:max_images]

    info(f"Found {len(images_df)} unique images")
    if not parse_timestamps:
        images_df["media_type"] = MediaType.IMAGE
        return images_df

    pattern1 = re.compile(r'\d{8}T\d{6}\.\d+Z')
    pattern2 = re.compile(r'(high_mag_cam|low_mag_cam)-(\d{16})')

    # Grab any additional metadata from the image name,
    iso_datetime = {}
    for index, row in images_df.iterrows():
        image_name = row["media_path"]
        if image_name.startswith("http"):
            # Try to get timestamp from URL if possible, otherwise we need to handle it
            # For now, let's just use the filename part of the URL
            image_name = image_name.split("/")[-1]
        matches = re.findall(pattern1, image_name)
        if matches:
            datetime_str = matches[0]
            debug(f"Found datetime string: {datetime_str} in image name: {image_name}")
            dt = datetime.strptime(datetime_str, "%Y%m%dT%H%M%S.%fZ")
            dt_utc = pytz.utc.localize(dt)
            iso_datetime[index] = dt_utc

        matches = re.findall(pattern2, image_name)
        if matches:
            us_timestamp = int(matches[0][1])
            debug(f"Found us timestamp: {us_timestamp} in image name: {image_name}")
            seconds = us_timestamp // 1_000_000
            microseconds = us_timestamp % 1_000_000
            dt_utc = datetime.fromtimestamp(seconds, tz=timezone.utc).replace(microsecond=microseconds)
            iso_datetime[index] = dt_utc

    images_df["iso_datetime"] = iso_datetime
    images_df["media_type"] =  MediaType.IMAGE

    # Check for NaT in iso_datetime and drop those rows
    images_df = images_df.dropna(subset=["iso_datetime"]).reset_index(drop=True)
    return images_df
