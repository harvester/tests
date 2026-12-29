"""
Image CRD Implementation
Uses Kubernetes Custom Resources for VirtualMachineImage operations
"""
import time
from kubernetes import client
from kubernetes.client.rest import ApiException
from crd import (
    get_cr, create_cr, delete_cr, list_cr, patch_cr,
    wait_for_cr_deleted, wait_for_cr_condition
)
from constant import (
    HARVESTER_API_GROUP, HARVESTER_API_VERSION,
    VIRTUALMACHINEIMAGE_PLURAL, VIRTUALMACHINEIMAGE_CRD, DEFAULT_NAMESPACE,
    VIRTUALMACHINEIMAGEDOWNLOADER_PLURAL,
    LONGHORN_API_GROUP, LONGHORN_API_VERSION, LONGHORN_NAMESPACE,
    BACKINGIMAGE_PLURAL,
    IMAGE_STATE_ACTIVE, IMAGE_STATE_IMPORTING, IMAGE_STATE_FAILED,
    IMAGE_SOURCE_DOWNLOAD,
    LABEL_TEST, LABEL_TEST_VALUE,
    DEFAULT_TIMEOUT
)
from image.base import Base
from utility.utility import logging, get_retry_count_and_interval


class CRD(Base):
    """
    Image CRD implementation
    Uses harvesterhci.io/v1beta1 VirtualMachineImage CRD
    """

    def __init__(self):
        self.obj_api = client.CustomObjectsApi()
        self.retry_count, self.retry_interval = get_retry_count_and_interval()

    def create_from_url(self, image_name, image_url, checksum="", **kwargs):
        """
        Create a VirtualMachineImage from URL

        CRD Structure:
        apiVersion: harvesterhci.io/v1beta1
        kind: VirtualMachineImage
        spec:
          displayName: "Display Name"
          sourceType: download
          url: "https://..."
        """
        namespace = kwargs.get('namespace', DEFAULT_NAMESPACE)
        display_name = kwargs.get('display_name', image_name)
        description = kwargs.get('description', f'Test image {image_name}')
        retry = kwargs.get('retry', None)
        # 'restore' with a backup-store URL (…?backingImage=<name>) is what
        # Harvester itself creates when syncing image metadata from the
        # backup target into a cluster where the image is missing.
        source_type = kwargs.get('source_type') or IMAGE_SOURCE_DOWNLOAD

        body = {
            "apiVersion": f"{HARVESTER_API_GROUP}/{HARVESTER_API_VERSION}",
            "kind": "VirtualMachineImage",
            "metadata": {
                "name": image_name,
                "namespace": namespace,
                "labels": {
                    LABEL_TEST: LABEL_TEST_VALUE
                },
                "annotations": {
                    "field.cattle.io/description": description
                }
            },
            "spec": {
                "displayName": display_name,
                "sourceType": source_type,
                "url": image_url
            }
        }

        # Add checksum if provided
        if checksum:
            body["spec"]["checksum"] = checksum

        # Import onto a third-party StorageClass (e.g. LVM) through the CDI
        # backend instead of the default Longhorn backing image.
        storage_class = kwargs.get('storage_class', '')
        if storage_class:
            body["spec"]["targetStorageClassName"] = storage_class
            body["spec"]["backend"] = kwargs.get('backend', 'cdi')

        # spec.backingImageName pins the Longhorn BackingImage AND the
        # StorageClass Harvester creates for the image to this exact name,
        # instead of the UID-derived vmi-<uid> / lh-<uid> defaults.
        backing_image_name = kwargs.get('backing_image_name', '')
        if backing_image_name:
            body["spec"]["backingImageName"] = backing_image_name

        # spec.retry (import retry limit, cluster default 3). retry=0 makes a
        # doomed import (e.g. bad checksum) fail on the first attempt instead
        # of re-downloading the whole image several times.
        if retry is not None:
            body["spec"]["retry"] = int(retry)

        try:
            logging(f"Creating VirtualMachineImage {namespace}/{image_name}")
            result = create_cr(             # NOQA
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                body=body
            )

            # Wait for image to be created
            self.wait_for_image_created(image_name, namespace)

            return f"{namespace}/{image_name}"

        except ApiException as e:
            logging(f"Failed to create image {image_name}: {e}")
            raise Exception(f"Failed to create image: {e.status}, {e.reason}")

    def create_from_file(self, image_name, file_path, namespace=DEFAULT_NAMESPACE):
        raise NotImplementedError("File upload is available only through the REST strategy")

    def try_create(self, image_name, image_url="", source_type="download",
                   checksum="", namespace=DEFAULT_NAMESPACE, **kwargs):
        """Attempt to create an image for negative testing.

        Never raises on API rejection; returns {success, code, message} so a
        caller can assert on the failure code/reason (e.g. empty url/data).
        Optional kwargs backing_image_name / backend / storage_class map to
        the matching spec fields, so CRD (CEL) and webhook rules on them can
        be exercised.
        """
        body = {
            "apiVersion": f"{HARVESTER_API_GROUP}/{HARVESTER_API_VERSION}",
            "kind": "VirtualMachineImage",
            "metadata": {
                "name": image_name,
                "namespace": namespace,
                "labels": {
                    LABEL_TEST: LABEL_TEST_VALUE
                }
            },
            "spec": {
                "displayName": image_name,
                "sourceType": source_type,
                "url": image_url
            }
        }
        if checksum:
            body["spec"]["checksum"] = checksum
        for kwarg, field in (("backing_image_name", "backingImageName"),
                             ("backend", "backend"),
                             ("storage_class", "targetStorageClassName")):
            if kwargs.get(kwarg):
                body["spec"][field] = kwargs[kwarg]

        try:
            create_cr(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                body=body
            )
            logging(f"Image {namespace}/{image_name} was unexpectedly created "
                    f"(sourceType='{source_type}', url='{image_url}')", "WARNING")
            return {"success": True, "code": 201, "message": ""}
        except ApiException as e:
            logging(f"Image {namespace}/{image_name} rejected as expected "
                    f"(status={e.status}): {e.reason}")
            return {"success": False, "code": e.status,
                    "message": e.body or e.reason or ""}

    def try_get(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Attempt to get an image; returns {success, code, message}."""
        try:
            self.get(image_name, namespace)
            return {"success": True, "code": 200, "message": ""}
        except ApiException as e:
            return {"success": False, "code": e.status,
                    "message": e.body or e.reason or ""}

    def try_delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Attempt to delete an image; returns {success, code, message}.

        Unlike delete(), this does NOT swallow a 404 so callers can assert that
        deleting a missing image is rejected.
        """
        try:
            delete_cr(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                name=image_name
            )
            return {"success": True, "code": 200, "message": ""}
        except ApiException as e:
            logging(f"Delete of image {namespace}/{image_name} returned "
                    f"status={e.status}: {e.reason}")
            return {"success": False, "code": e.status,
                    "message": e.body or e.reason or ""}

    def try_update_spec(self, image_name, spec, namespace=DEFAULT_NAMESPACE):
        """Attempt to merge-patch spec fields of an image for negative testing.

        Never raises on API rejection; returns {success, code, message}. A
        None value removes the field from the spec.
        """
        try:
            patch_cr(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                name=image_name,
                body={"spec": spec}
            )
            logging(f"Image {namespace}/{image_name} spec was unexpectedly "
                    f"updated with {spec}", "WARNING")
            return {"success": True, "code": 200, "message": ""}
        except ApiException as e:
            logging(f"Spec update of image {namespace}/{image_name} rejected "
                    f"as expected (status={e.status}): {e.reason}")
            return {"success": False, "code": e.status,
                    "message": e.body or e.reason or ""}

    def update(self, image_name, metadata, namespace=DEFAULT_NAMESPACE):
        """Patch an image's metadata (labels/annotations). Returns the CR."""
        body = {"metadata": metadata}
        return patch_cr(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGE_PLURAL,
            name=image_name,
            body=body
        )

    def get_metadata(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Return the metadata block of an image"""
        cr = self.get(image_name, namespace)
        return cr.get("metadata", {})

    def get_spec(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Return the spec block of an image"""
        cr = self.get(image_name, namespace)
        return cr.get("spec", {})

    def supports_backing_image_name(self):
        """True when the installed VirtualMachineImage CRD schema has
        spec.backingImageName (harvester/harvester#11641; master and the
        v1.9 backport). Detecting the field beats comparing versions: the
        release parser cannot tell a v1.9.1 rc that predates the backport
        from one that carries it.
        """
        crd = client.ApiextensionsV1Api().read_custom_resource_definition(
            VIRTUALMACHINEIMAGE_CRD)
        for version in crd.spec.versions:
            if version.name != HARVESTER_API_VERSION or not version.schema:
                continue
            props = version.schema.open_apiv3_schema.properties or {}
            spec_props = getattr(props.get("spec"), "properties", None) or {}
            return "backingImageName" in spec_props
        return False

    def get_backing_image(self, backing_image_name):
        """Return the Longhorn BackingImage CR with this name, or None"""
        try:
            return get_cr(
                group=LONGHORN_API_GROUP,
                version=LONGHORN_API_VERSION,
                namespace=LONGHORN_NAMESPACE,
                plural=BACKINGIMAGE_PLURAL,
                name=backing_image_name
            )
        except ApiException as e:
            if e.status == 404:
                return None
            raise

    def delete(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Delete a VirtualMachineImage"""
        try:
            logging(f"Deleting VirtualMachineImage {namespace}/{image_name}")
            delete_cr(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                name=image_name
            )
        except ApiException as e:
            if e.status != 404:  # Ignore not found errors
                logging(f"Error deleting image {image_name}: {e}")
                raise

    def get(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Get a VirtualMachineImage"""
        return get_cr(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGE_PLURAL,
            name=image_name
        )

    def get_by_display_name(self, display_name: str, namespace=DEFAULT_NAMESPACE):
        matches = [
            image
            for image in self.list(namespace=namespace)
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

    def get_virtual_size(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Return the image's virtual size in bytes (status.virtualSize)"""
        image = self.get(image_name, namespace)
        return int(image.get("status", {}).get("virtualSize", 0))

    def request_export(self, image_name, namespace=DEFAULT_NAMESPACE):
        """
        Create the VirtualMachineImageDownloader that exports a CDI-backed image

        Harvester's download action looks the downloader up by the image's
        name, so the downloader must carry that name. Its controller converts
        the image volume to qcow2 and serves it from a Deployment named
        <image>-downloader.
        """
        body = {
            "apiVersion": f"{HARVESTER_API_GROUP}/{HARVESTER_API_VERSION}",
            "kind": "VirtualMachineImageDownloader",
            "metadata": {
                "name": image_name,
                "namespace": namespace,
                "labels": {LABEL_TEST: LABEL_TEST_VALUE},
            },
            "spec": {
                "imageName": image_name,
                "compressType": "qcow2",
            },
        }
        logging(f"Requesting export of image {namespace}/{image_name}")
        return create_cr(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGEDOWNLOADER_PLURAL,
            body=body
        )

    def get_export(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Get the VirtualMachineImageDownloader of an image"""
        return get_cr(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGEDOWNLOADER_PLURAL,
            name=image_name
        )

    def _export_server_image(self, image_name, namespace):
        """Image of the export server container, for failure messages"""
        try:
            deployment = client.AppsV1Api().read_namespaced_deployment(
                f"{image_name}-downloader", namespace)
        except ApiException as e:
            return f"<deployment not readable: {e.status}>"
        containers = deployment.spec.template.spec.containers or []
        return repr(containers[0].image) if containers else "<no containers>"

    def wait_for_export_ready(self, image_name, timeout=DEFAULT_TIMEOUT,
                              namespace=DEFAULT_NAMESPACE):
        """Wait until the downloader reports status Ready and a download URL"""
        endtime = time.time() + timeout
        status, last_seen = {}, None
        while time.time() < endtime:
            try:
                status = self.get_export(image_name, namespace).get("status", {})
                if status.get("status") == "Ready" and status.get("downloadUrl"):
                    logging(f"Export of image {namespace}/{image_name} is ready: "
                            f"{status['downloadUrl']}")
                    return status["downloadUrl"]
                # Not Ready is never final: the controller retries failures, so
                # keep waiting and only log what changed.
                seen = (status.get("status"), [
                    (c.get("type"), c.get("status"), c.get("message"))
                    for c in status.get("conditions") or []])
                if seen != last_seen:
                    logging(f"Export of image {namespace}/{image_name} not ready yet: {seen}")
                    last_seen = seen
            except ApiException as e:
                logging(f"Error getting downloader {namespace}/{image_name}: {e.status}")
            time.sleep(self.retry_interval)

        # If the server Deployment is missing (404), the conditions say why it
        # could not be created. Harvester without the fix for
        # harvester/harvester#12583 leaves them empty.
        raise AssertionError(
            f"Export of image {namespace}/{image_name} not ready within {timeout}s: "
            f"status={status.get('status')!r}, "
            f"conditions={status.get('conditions')}, "
            f"export server image={self._export_server_image(image_name, namespace)}"
        )

    def delete_export(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Delete the downloader of an image; a missing one is not an error"""
        try:
            delete_cr(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGEDOWNLOADER_PLURAL,
                name=image_name
            )
        except ApiException as e:
            if e.status != 404:
                raise

    def wait_for_export_deleted(self, image_name, timeout=DEFAULT_TIMEOUT,
                                namespace=DEFAULT_NAMESPACE):
        """Wait for the downloader of an image to be gone"""
        wait_for_cr_deleted(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGEDOWNLOADER_PLURAL,
            name=image_name,
            timeout=timeout
        )

    def list(self, namespace=DEFAULT_NAMESPACE, label_selector=None):
        """List VirtualMachineImages"""
        result = list_cr(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGE_PLURAL,
            label_selector=label_selector
        )
        return result.get("items", [])

    def wait_for_image_created(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Wait for image CR to be created"""
        for i in range(self.retry_count):
            try:
                self.get(image_name, namespace)
                logging(f"VirtualMachineImage {namespace}/{image_name} created")
                return True
            except Exception:
                logging(f"Waiting for image to be created ({i})...")
                time.sleep(self.retry_interval)
        raise AssertionError(f"VirtualMachineImage {namespace}/{image_name} not created")

    def wait_for_downloaded(self, image_name, timeout=DEFAULT_TIMEOUT):
        """
        Wait for image to be downloaded
        Check status.downloadPercent == 100 and condition Initialized=True
        """
        namespace = DEFAULT_NAMESPACE
        endtime = time.time() + timeout
        last_log_time = 0

        while time.time() < endtime:
            try:
                image = self.get(image_name, namespace)
                status = image.get("status", {})

                # 'progress' alone is not a success signal (it reaches 100 even
                # when checksum verification later fails); Imported=True is.
                download_percent = status.get("progress", 0)
                conditions = status.get("conditions", [])
                for condition in conditions:
                    is_imported = condition.get("type") == "Imported"
                    is_true = condition.get("status") == "True"
                    if is_imported and is_true:
                        logging(f"Image {namespace}/{image_name} downloaded successfully")
                        return True
                now = time.time()
                if now - last_log_time >= 30:
                    logging(f"Waiting for image download: {download_percent}%...")
                    last_log_time = now
            except Exception as e:
                logging(f"Error checking image status: {e}")
            time.sleep(self.retry_interval)
        raise AssertionError(f"Image {namespace}/{image_name} did not download within {timeout}s")

    def wait_for_ready(self, image_name, timeout=DEFAULT_TIMEOUT):
        """
        Wait for image to be ready
        Check for Ready condition
        """
        namespace = DEFAULT_NAMESPACE

        try:
            wait_for_cr_condition(
                group=HARVESTER_API_GROUP,
                version=HARVESTER_API_VERSION,
                namespace=namespace,
                plural=VIRTUALMACHINEIMAGE_PLURAL,
                name=image_name,
                condition_type="Ready",
                condition_status="True",
                timeout=timeout
            )
            logging(f"Image {namespace}/{image_name} is ready")
            return True
        except Exception as e:
            logging(f"Image did not become ready: {e}")
            raise

    def wait_for_deleted(self, image_name, timeout=DEFAULT_TIMEOUT):
        """Wait for image to be deleted"""
        namespace = DEFAULT_NAMESPACE

        wait_for_cr_deleted(
            group=HARVESTER_API_GROUP,
            version=HARVESTER_API_VERSION,
            namespace=namespace,
            plural=VIRTUALMACHINEIMAGE_PLURAL,
            name=image_name,
            timeout=timeout
        )

    def get_status(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Get image status"""
        image = self.get(image_name, namespace)
        status = image.get("status", {})

        # Determine state, mirroring Harvester's own semantics
        # (pkg/image/common/operator.go):
        #  - Imported=True is the only success signal. progress is NOT one: it
        #    hits (and after a failure stays at) 100 during every download
        #    attempt even for a bad checksum, since the checksum is verified
        #    only after the download completes.
        #  - RetryLimitExceeded must be checked by STATUS, not mere presence:
        #    while retries remain the condition exists with status False, and a
        #    successful import resets it to False as well.
        conditions = status.get("conditions", [])
        progress = status.get('progress', 0)

        def cond_is_true(cond_type):
            return any(
                c.get('type') == cond_type and c.get('status') == 'True'
                for c in conditions
            )

        if cond_is_true('Imported'):
            state = IMAGE_STATE_ACTIVE
        elif cond_is_true('RetryLimitExceeded'):
            state = IMAGE_STATE_FAILED
        elif conditions or progress:
            state = IMAGE_STATE_IMPORTING
        else:
            state = "Unknown"

        return {
            'state': state,
            'download_percent': progress,
            'size': status.get('size', 0),
            'failed': status.get('failed', 0),
            'conditions': conditions,
            'storage_class_name': status.get('storageClassName', '')
        }

    def exists(self, image_name, namespace=DEFAULT_NAMESPACE):
        """Check if image exists"""
        try:
            self.get(image_name, namespace)
            return True
        except Exception:
            return False

    def cleanup(self):
        """Clean up all test images"""
        logging('Cleaning up test images')

        try:
            # List all images with test label
            images = self.list(
                namespace=DEFAULT_NAMESPACE,
                label_selector=f"{LABEL_TEST}={LABEL_TEST_VALUE}"
            )

            for image in images:
                image_name = image['metadata']['name']
                namespace = image['metadata']['namespace']

                try:
                    logging(f'Deleting test image: {namespace}/{image_name}')
                    self.delete(image_name, namespace)
                except Exception as e:
                    logging(f'Error deleting image {image_name}: {e}', 'WARNING')
        except Exception as e:
            logging(f'Error during image cleanup: {e}', 'WARNING')
