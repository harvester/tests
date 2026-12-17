"""
Rancher dashboard widgets shared by Harvester pages.

Locator order (docs + AGENTS.md): get_by_role > get_by_label > get_by_test_id.
No CSS classes, no row/column indexes.
"""
from gui.components.labeled_select import LabeledSelect
from gui.components.prompt_remove import PromptRemove
from gui.components.sortable_table import SortableTable

__all__ = ["LabeledSelect", "PromptRemove", "SortableTable"]
