# AGENTS.md

Harvester test repo: pytest (`harvester_e2e_tests/`) and Robot Framework
(`harvester_robot_tests/`, see its README).

## Python
- flake8, max line length 99 (`tox.ini`). CI runs `tox -e pep8` on the whole repo,
  including `harvester_robot_tests/libs/`.

## Robot Framework
- Layers, never skip one: `tests/**/*.robot` -> `keywords/*.resource` ->
  `libs/keywords/*_keywords.py` -> `libs/<component>/*.py`.
- A `.robot` file only holds its local suite setup/teardown (incl. `Delete Suite
  Resources`). All other keywords belong in `keywords/*.resource` (review rule, PR #2949).
- Suite teardown deletes only the suite's own resources, never the global
  `Cleanup test resources` (breaks parallel runs under pabot).
- Use `Generate Unique Name` for resource names.
- Verify without a cluster: `robot --dryrun <suite>` from `harvester_robot_tests/`
  (use its `venv`).

## UI tests (Playwright, `HARVESTER_OPERATION_STRATEGY=gui`)
- UI = `libs/<component>/gui.py` (When-actions and Then-checks) + `libs/gui/` (session,
  `ResourcePage`, `components/`). Tag suites `ui`; `./run.sh -S gui` runs only `ui`
  suites (auto `--exclude NOTui`). Backend runs still run them through the API.
- Tag tests without an API version (login, navigation, YAML editor) `ui ui-only`;
  crd/rest runs exclude `ui-only`.
- A test that changes shared state (a host, settings) restores it through the
  API in its own teardown, also on failure.
- Given-setup and cleanup go through the API; When-actions and Then-checks
  go through the UI.
- Component selectors pick REST only when the strategy is `rest`
  (`if strategy == REST: Rest() else: CRD()`), never `== CRD else Rest`,
  which would send `gui` to REST.
- Locators: `get_by_role` > `get_by_label` > `get_by_test_id`. No CSS classes,
  no index/row-column selectors, no sleeps (use `expect`).
- Name tests `Test <Action> <Feature>` and write them as Given/When/Then steps,
  one test per case (no `Test Template` tables).
- Widgets shared by pages -> `libs/gui/components/`, one module each, imported
  from the module (`from gui.components.header import Header`). A screen that outgrows
  `gui.py`, or a UI-only screen -> `libs/gui/pages/`. Don't wrap plain inputs.
- Read the strategy only through `utility.get_operation_strategy()`.
- Find locators on the live UI with `page.locator("main").aria_snapshot()`.
- Full standards: README "UI Tests (GUI Strategy)".

More: `harvester_robot_tests/README.md`, `.github/COPILOT_INSTRUCTIONS.md`
