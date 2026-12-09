
"""
Image Keywords - creates Image() instance and delegates - NO direct API calls!
"""
import os
import sys

# Add the path to the utility module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../'))) # noqa E402
from utility.utility import logging # noqa E402
from image import Image # noqa E402
from constant import DEFAULT_TIMEOUT # noqa E402


class image_keywords:
    """Layer 3: Image keyword wrapper - creates Image component and delegates"""

    def __init__(self):
        self.image = Image()

    def cleanup_images(self):
        """Clean up all test images"""
        self.image.cleanup()

    def create_image_from_url(self, image_name, image_url, checksum="", **kwargs):
        """Create image from URL"""
        logging(f'Creating image {image_name}')
        self.image.create_from_url(image_name, image_url, checksum, **kwargs)

    def upload_image_file(self, image_name, file_path, namespace='default'):
        """Create an image by uploading a local file"""
        logging(f'Uploading image {image_name} from {file_path}')
        return self.image.create_from_file(image_name, file_path, namespace)

    def request_image_export(self, image_name, namespace='default'):
        """Create the downloader that exports an image as qcow2"""
        self.image.request_export(image_name, namespace)

    def wait_for_image_export_ready(self, image_name, timeout=DEFAULT_TIMEOUT,
                                    namespace='default'):
        """Wait for the image's downloader to be Ready"""
        return self.image.wait_for_export_ready(image_name, int(timeout), namespace)

    def delete_image_export(self, image_name, namespace='default'):
        """Delete the image's downloader, if any"""
        self.image.delete_export(image_name, namespace)

    def wait_for_image_export_deleted(self, image_name, timeout=DEFAULT_TIMEOUT,
                                      namespace='default'):
        """Wait for the image's downloader to be gone"""
        self.image.wait_for_export_deleted(image_name, int(timeout), namespace)

    def exported_image_should_be_qcow2_holding_image(self, image_name,
                                                     size_alignment=4 * 1024 * 1024,
                                                     timeout=DEFAULT_TIMEOUT,
                                                     namespace='default'):
        """
        Download the image and check it is a qcow2 holding the whole image

        The virtual size is read from the qcow2 header (big-endian u64 at
        offset 24). The export converts the whole image volume, which storage
        may round up: LVM allocates whole extents (4 MiB by default) while the
        PVC still reports the requested size. So the virtual size must equal
        the VirtualMachineImage's status.virtualSize rounded up to
        size_alignment (pass 1 for storage that does not round).
        """
        image_size = self.image.get_virtual_size(image_name, namespace)
        alignment = int(size_alignment)
        expected = -(-image_size // alignment) * alignment
        result = self.image.download(image_name, int(timeout), namespace)
        header = result["header"]

        assert result["filename"].endswith(".qcow2"), (
            f"Exported file name is not a .qcow2: {result['filename']!r}")
        assert len(header) >= 32, f"Exported image is truncated: {result['size']} bytes"
        assert header[:4] == b"QFI\xfb", (
            f"Exported image is not a qcow2, header starts with {header[:4]!r}")
        virtual_size = int.from_bytes(header[24:32], "big")
        assert image_size > 0 and virtual_size == expected, (
            f"Exported qcow2 virtual size {virtual_size} != {expected} (image virtual "
            f"size {image_size} rounded up to {alignment} bytes)")
        logging(f"Exported image {image_name}: qcow2, virtual size {virtual_size} "
                f"(image {image_size}), {result['size']} bytes")

    def wait_for_image_downloaded(self, image_name, timeout=DEFAULT_TIMEOUT):
        """Wait for image to be downloaded"""
        logging(f'Waiting for image {image_name} to be downloaded')
        self.image.wait_for_downloaded(image_name, timeout)

    def wait_for_image_ready(self, image_name, timeout=DEFAULT_TIMEOUT):
        """Wait for image to be ready"""
        logging(f'Waiting for image {image_name} to be ready')
        self.image.wait_for_ready(image_name, timeout)

    def delete_image(self, image_name, namespace='default'):
        """Delete an image"""
        logging(f'Deleting image {image_name}')
        self.image.delete(image_name, namespace)

    def wait_for_image_deleted(self, image_name, timeout=DEFAULT_TIMEOUT):
        """Wait for image to be deleted"""
        logging(f'Waiting for image {image_name} to be deleted')
        self.image.wait_for_deleted(image_name, timeout)

    def get_image_status(self, image_name, namespace='default'):
        """Get image status"""
        logging(f'Getting status for image {image_name}')
        return self.image.get_status(image_name, namespace)

    def list_images(self, namespace='default'):
        """List all images"""
        logging('Listing all images')
        return self.image.list(namespace)

    def get_image_by_display_name(self, display_name: str, namespace='default'):
        """Return the complete image matching an exact display name.
        """
        return self.image.get_by_display_name(display_name, namespace)

    def image_exists(self, image_name, namespace='default'):
        """Check if image exists"""
        return self.image.exists(image_name, namespace)

    def try_create_image(self, image_name, image_url="", source_type="download",
                         checksum="", namespace='default', **kwargs):
        """Attempt to create an image for negative testing; returns result dict.
        kwargs (backing_image_name, backend, storage_class) map to spec fields.
        """
        logging(f'Attempting to create image {namespace}/{image_name} '
                f'(sourceType={source_type}, url={image_url}, {kwargs}) (negative test)')
        return self.image.try_create(image_name, image_url, source_type, checksum,
                                     namespace, **kwargs)

    def try_update_image_spec(self, image_name, namespace='default', **spec):
        """Attempt to patch spec fields (negative testing); returns result dict.
        Pass a field as None to remove it from the spec.
        """
        logging(f'Attempting to update spec of image {namespace}/{image_name} '
                f'with {spec} (negative test)')
        return self.image.try_update_spec(image_name, spec, namespace)

    def try_get_image(self, image_name, namespace='default'):
        """Attempt to get an image for negative testing; returns result dict"""
        logging(f'Attempting to get image {image_name} (negative test)')
        return self.image.try_get(image_name, namespace)

    def try_delete_image(self, image_name, namespace='default'):
        """Attempt to delete an image for negative testing; returns result dict"""
        logging(f'Attempting to delete image {image_name} (negative test)')
        return self.image.try_delete(image_name, namespace)

    def update_image(self, image_name, metadata, namespace='default'):
        """Update an image's metadata (labels/annotations)"""
        logging(f'Updating image {image_name} metadata')
        return self.image.update(image_name, metadata, namespace)

    def get_image_metadata(self, image_name, namespace='default'):
        """Return the metadata block of an image"""
        return self.image.get_metadata(image_name, namespace)

    def get_image_spec(self, image_name, namespace='default'):
        """Return the spec block of an image"""
        return self.image.get_spec(image_name, namespace)

    def cluster_supports_backing_image_name(self):
        """True when the VirtualMachineImage CRD exposes spec.backingImageName"""
        return self.image.supports_backing_image_name()

    def get_backing_image(self, backing_image_name):
        """Return the Longhorn BackingImage CR with this name, or None"""
        logging(f'Getting longhorn BackingImage {backing_image_name}')
        return self.image.get_backing_image(backing_image_name)
