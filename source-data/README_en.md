# source-data

This directory stores reviewable summary data used for the release.

- `release_checks.json`: version, test result, code size, diagram counts, and boundary statements.

The data comes from local test runs and source statistics. It contains no model weights, secrets, internal host names, or absolute paths. Update this directory and README statistics if tests or code size change before release.

Verification command: `python -X utf8 -m unittest discover -s tests`.