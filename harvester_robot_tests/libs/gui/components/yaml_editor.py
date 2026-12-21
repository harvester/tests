"""YamlEditor: the dashboard's "Edit YAML" CodeMirror editor"""


class YamlEditor:
    def __init__(self, page, expect):
        self.page = page
        self.expect = expect
        self.editor = page.get_by_role("textbox", name="YAML Editor")

    def add_mapping_entry(self, mapping_key, entry):
        """Type `entry` (e.g. "key: value") as the first entry of the mapping
        `mapping_key:` (e.g. "annotations"), the way a user would.

        CodeMirror renders only the visible lines, so the YAML can't be read
        and replaced as a whole. Instead the cursor goes to the start of the
        mapping's first entry (Home = end of its indentation, also for wrapped
        lines), types the entry and presses Enter: both lines keep the
        existing entry's indentation.
        """
        self.expect(self.editor).to_be_visible()
        self.editor.get_by_text(f"{mapping_key}:", exact=True).first.click()
        keyboard = self.page.keyboard
        keyboard.press("End")
        keyboard.press("ArrowDown")
        keyboard.press("Home")
        keyboard.type(entry)
        keyboard.press("Enter")
        self.expect(self.editor).to_contain_text(entry)
