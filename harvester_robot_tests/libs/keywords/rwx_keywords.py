"""Robot keyword wrappers for the host-side RWX component."""

from rwx.rwx import RWX


class rwx_keywords:
    ROBOT_LIBRARY_SCOPE = "SUITE"

    def __init__(self):
        self.rwx = None

    def initialize_rwx(self, name, output_dir):
        self.rwx = RWX(name, output_dir)

    def prepare_rwx_network(self):
        self.rwx.prepare_network()

    def reserve_rwx_address(self):
        self.rwx.reserve_address()

    def create_rwx_volume(self):
        self.rwx.create_volume()

    def enable_rwx_volume(self):
        self.rwx.enable_volume()

    def create_rwx_guest(self, image_url):
        self.rwx.create_guest(image_url)

    def replace_share_manager(self):
        self.rwx.replace_share_manager()

    def verify_rwx_recovery(self):
        self.rwx.verify_recovery()

    def collect_rwx_diagnostics(self):
        if self.rwx:
            self.rwx.diagnostics()

    def cleanup_rwx(self):
        if self.rwx:
            self.rwx.cleanup()
