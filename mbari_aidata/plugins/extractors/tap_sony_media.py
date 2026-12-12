# mbari_aidata, Apache-2.0 license
# Filename: plugins/extractor/tap_sony_media.py
# Description: Extracts data from SONY image meta data
from datetime import datetime
import io
from urllib.request import urlopen

import pandas as pd
from pathlib import Path
import piexif  # type: ignore
import pytz

from mbari_aidata.logger import info, err
from mbari_aidata.plugins.extractors.media_types import MediaType


def extract_media(media_path: Path, max_images: int = -1) -> pd.DataFrame:
    """Extracts SONY image meta data"""

    # Create a dataframe to store the combined data in an image_path column in sorted order
    images_df = pd.DataFrame()
    images_df["media_path"] = []
    allowed_extensions = [".png", ".jpg", ".jpeg", ".JPG", ".JPEG", ".PNG"]

    # Check if media_path is a txt file containing list of paths
    if media_path.is_file() and media_path.suffix.lower() == '.txt':
        with open(media_path, 'r') as f:
            paths = [line.strip() for line in f if line.strip()]
        images_df["media_path"] = [p for p in paths if
                                   p.startswith("http") or
                                   Path(p).suffix.lower() in [ext.lower() for ext in allowed_extensions]]
    elif media_path.is_dir():
        images_df["media_path"] = [str(file) for file in media_path.rglob("*") if
                                   file.suffix.lower() in allowed_extensions]
    elif media_path.is_file():
        images_df["media_path"] = [str(media_path)]
        # Keep only if it has acceptable extension
        images_df = images_df[images_df["media_path"].str.endswith(tuple(allowed_extensions))]

    images_df = images_df.sort_values(by="media_path").reset_index(drop=True)

    if max_images > 0:
        images_df = images_df.head(max_images)

    # Check for empty dataframe
    if images_df.empty:
        info("No images found")
        return images_df

    # Read in the exif data from the image
    info(f"Reading exif data from {len(images_df)} images")

    make = []
    model = []
    altitude = []
    latitude = []
    longitude = []
    date = []
    failed_indexes = []
    sorted_df = images_df.sort_values(by="media_path")
    for i, row in sorted_df.iterrows():
        info(f"Reading EXIF data in {row.media_path}")
        try:
            # Handle HTTP URLs by reading first 200KB (sufficient for EXIF data in most cases)
            if str(row.media_path).startswith("http"):
                try:
                    response = urlopen(row.media_path)
                    partial_data = response.read(200_000)
                    # piexif.load() can work with bytes directly
                    exif = piexif.load(partial_data)
                except Exception as partial_error:
                    # If partial read fails, try reading the full image
                    info(f"Partial read failed ({str(partial_error)}), reading full image...")
                    response = urlopen(row.media_path)
                    full_data = response.read()
                    exif = piexif.load(full_data)
            else:
                # Handle local files
                exif = piexif.load(row.media_path)

            # Get the date and time the image was taken
            date_time_str = exif["Exif"][piexif.ExifIFD.DateTimeOriginal].decode("utf-8")
            dt = datetime.strptime(date_time_str, "%Y:%m:%d %H:%M:%S")
            dt_utc = pytz.utc.localize(dt)
            date.append(dt_utc)
            # Get the latitude and longitude the image was taken
            lat = exif["GPS"][piexif.GPSIFD.GPSLatitude]
            lon = exif["GPS"][piexif.GPSIFD.GPSLongitude]
            # Convert the latitude and longitude to decimal degrees
            lat = lat[0][0] / lat[0][1] + lat[1][0] / lat[1][1] / 60 + lat[2][0] / lat[2][1] / 3600
            lon = lon[0][0] / lon[0][1] + lon[1][0] / lon[1][1] / 60 + lon[2][0] / lon[2][1] / 3600
            # Convert the latitude and longitude to negative if necessary
            if exif["GPS"][piexif.GPSIFD.GPSLatitudeRef] == "S":
                lat = -lat
                # if exif['GPS'][piexif.GPSIFD.GPSLongitudeRef] == 'W':
                lon = -lon
            latitude.append(lat)
            longitude.append(lon)
            # Get the altitude the image was taken
            alt = exif["GPS"][piexif.GPSIFD.GPSAltitude][0] / exif["GPS"][piexif.GPSIFD.GPSAltitude][1]
            altitude.append(alt)
            # Get the camera make
            make.append(exif["0th"][piexif.ImageIFD.Make].decode("utf-8"))
            model.append(exif["0th"][piexif.ImageIFD.Model].decode("utf-8"))

        except Exception as e:
            err(f"Failed to read EXIF from {row.media_path}: {str(e)}")
            failed_indexes.append(i)

    # Remove any failed indexes
    modified_df = sorted_df.drop(failed_indexes)

    modified_df["make"] = make
    modified_df["model"] = model
    modified_df["altitude"] = altitude
    modified_df["latitude"] = latitude
    modified_df["longitude"] = longitude
    modified_df["date"] = date
    modified_df["media_type"] = MediaType.IMAGE
    info(f"Done")
    return modified_df
