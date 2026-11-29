import io
import os
import uuid

from flask import current_app, redirect, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError

from errors import ApiError


class LocalStorage:
    def _path(self, key):
        root = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
        path = os.path.realpath(os.path.join(root, key))
        try:
            outside_root = os.path.commonpath((root, path)) != root
        except ValueError:
            outside_root = True
        if outside_root:
            raise ApiError("Invalid storage key.", 400, "invalid_storage_key")
        return path

    def put(self, key, data):
        path = self._path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as output:
            output.write(data)

    def delete(self, key):
        if not key or key.startswith(("http://", "https://")):
            return
        path = self._path(key)
        if os.path.isfile(path):
            os.remove(path)

    def send(self, key):
        return send_from_directory(current_app.config["UPLOAD_FOLDER"], key, max_age=86400)


class S3Storage:
    def __init__(self):
        import boto3

        self.bucket = current_app.config["STORAGE_BUCKET"]
        self.public_url = (current_app.config.get("STORAGE_PUBLIC_URL") or "").rstrip("/")
        self.client = boto3.client(
            "s3",
            endpoint_url=current_app.config.get("STORAGE_ENDPOINT_URL"),
            region_name=current_app.config.get("STORAGE_REGION"),
        )

    def put(self, key, data):
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType="image/jpeg",
            CacheControl="public, max-age=31536000, immutable",
        )

    def delete(self, key):
        if key and not key.startswith(("http://", "https://")):
            self.client.delete_object(Bucket=self.bucket, Key=key)

    def send(self, key):
        if self.public_url:
            return redirect(f"{self.public_url}/{key}", code=302)
        url = self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=900
        )
        return redirect(url, code=302)


def get_storage():
    return S3Storage() if current_app.config["STORAGE_BACKEND"] == "s3" else LocalStorage()


def save_photo(file):
    if not file or not file.filename:
        raise ApiError("A profile photo is required.", 400, "invalid_photo")
    try:
        file.stream.seek(0)
        image = Image.open(file.stream)
        if image.width * image.height > current_app.config["MAX_IMAGE_SOURCE_PIXELS"]:
            raise ApiError("The uploaded image has too many pixels.", 400, "invalid_photo")
        image.verify()
        file.stream.seek(0)
        image = ImageOps.exif_transpose(Image.open(file.stream))
        if getattr(image, "is_animated", False):
            image.seek(0)
        image.thumbnail(
            (current_app.config["MAX_IMAGE_DIMENSION"], current_app.config["MAX_IMAGE_DIMENSION"]),
            Image.Resampling.LANCZOS,
        )
        if image.mode != "RGB":
            background = Image.new("RGB", image.size, "white")
            if "A" in image.getbands():
                background.paste(image, mask=image.getchannel("A"))
            else:
                background.paste(image)
            image = background
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=88, optimize=True)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ApiError("The uploaded file is not a valid image.", 400, "invalid_photo") from exc

    key = f"profiles/{uuid.uuid4().hex}.jpg"
    get_storage().put(key, output.getvalue())
    return key
