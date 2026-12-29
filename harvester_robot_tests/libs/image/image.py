"""
Image Component - delegates to CRD or REST implementation
"""
import os

from constant import HarvesterOperationStrategy, DEFAULT_NAMESPACE
from image.rest import Rest
from image.crd import CRD


class Image:
    """Image component - selects implementation by HARVESTER_OPERATION_STRATEGY"""
    def __init__(self):
        strategy_str = os.getenv("HARVESTER_OPERATION_STRATEGY", "crd").lower()
        if strategy_str == HarvesterOperationStrategy.REST.value:
            self.image = Rest()
        else:
            self.image = CRD()

        # For restricted functions
        self.rest = Rest()
        self.crd = CRD()

    def create_from_url(self, image_name, image_url, checksum="", **kwargs):
        return self.image.create_from_url(image_name, image_url, checksum, **kwargs)

    def create_from_file(self, image_name, file_path, namespace=DEFAULT_NAMESPACE):
        # File upload is available only through the REST strategy
        return self.rest.create_from_file(image_name, file_path, namespace)

    # Export: the VirtualMachineImageDownloader is handled through its CRD in
    # either strategy, and the download itself is a REST action.
    def request_export(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.crd.request_export(image_name, namespace)

    def wait_for_export_ready(self, image_name, timeout, namespace=DEFAULT_NAMESPACE):
        return self.crd.wait_for_export_ready(image_name, timeout, namespace)

    def delete_export(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.crd.delete_export(image_name, namespace)

    def wait_for_export_deleted(self, image_name, timeout, namespace=DEFAULT_NAMESPACE):
        return self.crd.wait_for_export_deleted(image_name, timeout, namespace)

    def download(self, image_name, timeout, namespace=DEFAULT_NAMESPACE):
        return self.rest.download(image_name, namespace, timeout)

    def get_virtual_size(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.crd.get_virtual_size(image_name, namespace)

    def wait_for_downloaded(self, image_name, timeout):
        return self.image.wait_for_downloaded(image_name, timeout)

    def wait_for_ready(self, image_name, timeout):
        return self.image.wait_for_ready(image_name, timeout)

    def try_create(self, image_name, image_url="", source_type="download",
                   checksum="", namespace=DEFAULT_NAMESPACE, **kwargs):
        return self.image.try_create(image_name, image_url, source_type, checksum,
                                     namespace, **kwargs)

    def try_get(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.image.try_get(image_name, namespace)

    def try_update_spec(self, image_name, spec, namespace=DEFAULT_NAMESPACE):
        return self.image.try_update_spec(image_name, spec, namespace)

    def try_delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.image.try_delete(image_name, namespace)

    def update(self, image_name, metadata, namespace=DEFAULT_NAMESPACE):
        return self.image.update(image_name, metadata, namespace)

    def get_metadata(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.image.get_metadata(image_name, namespace)

    def get_spec(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.image.get_spec(image_name, namespace)

    def supports_backing_image_name(self):
        return self.image.supports_backing_image_name()

    def get_backing_image(self, backing_image_name):
        return self.image.get_backing_image(backing_image_name)

    def delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        return self.image.delete(image_name, namespace)

    def wait_for_deleted(self, image_name, timeout):
        return self.image.wait_for_deleted(image_name, timeout)

    def get_status(self, image_name, namespace):
        return self.image.get_status(image_name, namespace)

    def list(self, namespace):
        return self.image.list(namespace)

    def get_by_display_name(self, display_name: str, namespace=DEFAULT_NAMESPACE):
        """Get an image by display name through the selected strategy.
        """
        return self.image.get_by_display_name(display_name, namespace)

    def exists(self, image_name, namespace):
        return self.image.exists(image_name, namespace)

    def cleanup(self):
        return self.image.cleanup()
