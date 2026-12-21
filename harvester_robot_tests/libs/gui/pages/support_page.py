"""SupportPage: Harvester Support (links, kubeconfig, support bundle)"""

import zipfile

import yaml

SUPPORT_PATH = "harvester/c/local/support"


class SupportPage:
    def __init__(self, session):
        self.session = session
        self.page = session.page
        self.expect = session.expect
        self.bundle_dialog = self.page.get_by_role("dialog").filter(
            has=self.page.get_by_role("heading", name="Generate a Support Bundle"))

    def goto(self):
        self.page.goto(self.session.url(SUPPORT_PATH))
        self.expect(self.page.get_by_role("heading", name="Harvester Support")).to_be_visible()

    def link_url(self, name):
        link = self.page.get_by_role("main").get_by_role("link", name=name, exact=True)
        self.expect(link).to_be_visible()
        return link.get_attribute("href")

    def download_kubeconfig(self, target_dir):
        """Download the kubeconfig, return (file name, parsed YAML)"""
        with self.page.expect_download() as download_info:
            self.page.get_by_role("button", name="Download KubeConfig").click()
        download = download_info.value
        path = f"{target_dir}/{download.suggested_filename}"
        download.save_as(path)
        with open(path) as f:
            return download.suggested_filename, yaml.safe_load(f)

    def open_bundle_dialog(self):
        self.page.get_by_role("button", name="Generate a Support Bundle").click()
        self.expect(self.bundle_dialog).to_be_visible()
        return self.bundle_dialog

    def generate_bundle(self, description=""):
        dialog = self.open_bundle_dialog()
        if description:
            dialog.get_by_role("textbox", name="Description").fill(description)
        dialog.get_by_role("button", name="Generate").click()
        return dialog

    def download_bundle(self, description, target_dir, timeout_s):
        """Generate a bundle and wait for the browser download it triggers.

        Returns (file name, number of directories, number of files) in the zip.
        """
        with self.page.expect_download(timeout=timeout_s * 1000) as download_info:
            self.generate_bundle(description)
        download = download_info.value
        path = f"{target_dir}/{download.suggested_filename}"
        download.save_as(path)
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        dirs = {n.rsplit("/", 1)[0] for n in names if "/" in n}
        files = [n for n in names if not n.endswith("/")]
        return download.suggested_filename, len(dirs), len(files)
