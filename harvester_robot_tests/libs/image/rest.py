"""
Image Rest Implementation - makes actual API calls using get_harvester_api_client()
"""
import time
from datetime import datetime, timedelta
from utility.utility import get_harvester_api_client
from utility.utility import get_retry_count_and_interval
from utility.utility import logging
from constant import DEFAULT_NAMESPACE, DEFAULT_TIMEOUT
from image.base import Base

# A qcow2 header starts with the magic, version, backing file offset and
# size, cluster bits, then the virtual size (big-endian u64 at offset 24).
QCOW2_HEADER_LEN = 32


class Rest(Base):
    """Image Rest implementation - makes actual API calls"""

    def __init__(self):
        self.retry_count, self.retry_interval = get_retry_count_and_interval()

    def create_from_url(self, image_name, image_url, checksum="", **kwargs):
        """Create image from URL"""
        if kwargs.get('source_type') not in (None, '', 'download'):
            raise NotImplementedError(
                "source_type other than download is only implemented for the "
                "CRD strategy; run with HARVESTER_OPERATION_STRATEGY=crd")
        api = get_harvester_api_client()

        code, data = api.images.create_by_url(image_name, image_url)
        assert code == 201, f"Failed to create image: {code}, {data}"

        return data['metadata']['namespace'] + '/' + image_name

    def create_from_file(self, image_name, file_path, namespace=DEFAULT_NAMESPACE):
        """Create an image and upload a local file."""
        api = get_harvester_api_client()
        return api.images.create_by_file(image_name, file_path, namespace)

    def download(self, image_name, namespace=DEFAULT_NAMESPACE, timeout=DEFAULT_TIMEOUT):
        """
        Download an image through the image's download action

        The body is streamed and discarded, so a large image does not fill
        memory or disk. Returns the served filename, the byte count and the
        first QCOW2_HEADER_LEN bytes for format checks.
        """
        api = get_harvester_api_client()
        path = api.images.DOWNLOAD_fmt.format(uid=image_name, ns=namespace)
        header, size = b"", 0
        with api._get(path, stream=True, timeout=(30, timeout)) as resp:
            assert resp.ok, (
                f"Failed to download image {namespace}/{image_name}: "
                f"{resp.status_code}, {resp.text[:500]}")
            disposition = resp.headers.get("Content-Disposition", "")
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if len(header) < QCOW2_HEADER_LEN:
                    header += chunk[:QCOW2_HEADER_LEN - len(header)]
                size += len(chunk)
        filename = disposition.split("filename=", 1)[-1].strip('"') if disposition else ""
        logging(f"Downloaded image {namespace}/{image_name} as {filename!r}: {size} bytes")
        return {"filename": filename, "size": size, "header": header}

    def wait_for_downloaded(self, image_name, timeout):
        """Wait for image to be downloaded"""
        api = get_harvester_api_client()

        endtime = datetime.now() + timedelta(seconds=timeout)
        last_percent = -1
        last_log_time = time.time()

        while endtime > datetime.now():
            code, data = api.images.get(image_name)
            if code == 200:
                status = data.get('status', {})
                # Harvester uses 'progress' field, not 'downloadPercent'
                download_percent = status.get('progress', 0)

                # Log progress only when it changes or every 30s
                now = time.time()
                if download_percent != last_percent or now - last_log_time >= 30:
                    logging(f"Image {image_name} download progress: {download_percent}%")
                    last_percent = download_percent
                    last_log_time = now

                if download_percent == 100:
                    conditions = status.get('conditions', [])
                    for condition in conditions:
                        if (
                            condition.get('type') == 'Initialized' and
                            condition.get('status') == 'True'
                        ):
                            logging(f"Image {image_name} downloaded successfully")
                            return True
            elif code == 404:
                logging(f"Image {image_name} not found yet, waiting...")
            else:
                logging(f"Got status code {code} while checking image: {data}")

            time.sleep(self.retry_interval)

        raise AssertionError(f"Image {image_name} did not download within {timeout}s")

    def wait_for_ready(self, image_name, timeout):
        """Wait for image to be ready"""
        api = get_harvester_api_client()

        endtime = datetime.now() + timedelta(seconds=timeout)
        while endtime > datetime.now():
            code, data = api.images.get(image_name)
            if code == 200:
                conditions = data.get('status', {}).get('conditions', [])
                for condition in conditions:
                    if condition.get('type') == 'Ready' and condition.get('status') == 'True':
                        return True
            time.sleep(3)

        raise AssertionError(f"Image {image_name} was not ready within {timeout}s")

    def try_create(self, image_name, image_url="", source_type="download",
                   checksum="", namespace=DEFAULT_NAMESPACE, **kwargs):
        """Negative-test helper. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "try_create is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def get_spec(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "get_spec is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def supports_backing_image_name(self):
        """Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "supports_backing_image_name is only implemented for the CRD "
            "strategy; run with HARVESTER_OPERATION_STRATEGY=crd")

    def get_backing_image(self, backing_image_name):
        """Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "get_backing_image is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def try_update_spec(self, image_name, spec, namespace=DEFAULT_NAMESPACE):
        """Negative-test helper. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "try_update_spec is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def try_get(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Negative-test helper. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "try_get is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def try_delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Negative-test helper. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "try_delete is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def update(self, image_name, metadata, namespace=DEFAULT_NAMESPACE):
        """Update image metadata. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "update is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def get_metadata(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Read image metadata. Only implemented for the CRD strategy."""
        raise NotImplementedError(
            "get_metadata is only implemented for the CRD strategy; "
            "run with HARVESTER_OPERATION_STRATEGY=crd")

    def delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Delete an image"""
        api = get_harvester_api_client()
        code, data = api.images.delete(image_name, namespace)
        assert code == 200, f"Failed to delete image: {code}, {data}"

    def wait_for_deleted(self, image_name, timeout):
        """Wait for image to be deleted"""
        api = get_harvester_api_client()

        endtime = datetime.now() + timedelta(seconds=timeout)
        while endtime > datetime.now():
            code, data = api.images.get(image_name)
            if code == 404:
                return True
            time.sleep(3)

        raise AssertionError(f"Image {image_name} was not deleted within {timeout}s")

    def get_status(self, image_name, namespace):
        """Get image status"""
        api = get_harvester_api_client()
        code, data = api.images.get(image_name, namespace)
        assert code == 200, f"Failed to get image status: {code}, {data}"

        status = data.get('status', {})
        # Harvester uses 'progress' field, not 'downloadPercent'
        progress = status.get('progress', 0)
        return {
            'state': 'Ready' if progress == 100 else 'Downloading',
            'download_percent': progress,
            'progress': progress,
            'size': status.get('size', 0),
            'conditions': status.get('conditions', [])
        }

    def get_by_display_name(self, display_name: str, namespace=DEFAULT_NAMESPACE):
        api = get_harvester_api_client()
        code, data = api.images.get("", namespace)
        assert code == 200, f"Failed to list images: {code}, {data}"

        matches = [
            image
            for image in data.get('items', [])
            if image.get("spec", {}).get("displayName") == display_name
        ]

        if not matches:
            raise LookupError(
                f"No VirtualMachineImage with displayName "
                f"{display_name!r} in namespace {namespace!r}"
            )

        if len(matches) > 1:
            names = [image["metadata"]["name"] for image in matches]
            raise ValueError(
                f"Multiple VirtualMachineImages match displayName "
                f"{display_name!r}: {names}"
            )

        return matches[0]

    def list(self, namespace):
        """List all images"""
        api = get_harvester_api_client()
        code, data = api.images.get("", namespace)
        assert code == 200, f"Failed to list images: {code}, {data}"

        images = []
        for item in data.get('items', []):
            images.append({
                'name': item['metadata']['name'],
                'namespace': item['metadata']['namespace'],
                'creation_time': item['metadata']['creationTimestamp'],
                'status': item.get('status', {})
            })

        return images

    def exists(self, image_name, namespace):
        """Check if image exists"""
        api = get_harvester_api_client()
        code, data = api.images.get(image_name, namespace)
        return code == 200

    def cleanup(self):
        """Clean up all test images"""
        logging('Cleaning up test images')
