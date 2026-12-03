"""These trees are DATA — reference example plugins for the scaffold golden
test and the Crucible D detectors — not sane-cli's own tests. Keep pytest from
descending into them and collecting their ``test_*.py`` files (which import
sane-core, a dependency sane-cli does not carry).
"""

collect_ignore = ["conformant", "nonconformant"]
