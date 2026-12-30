# SpyGlass engineering workflow

Keep a working release available. Separate browser measurements, local research measurements and product readiness in every release. Never transfer an accuracy claim from one engine to another.

Before a large job, record the user's goal, acceptance and stop conditions, estimated runtime, cost, storage and memory reserve. Check for active workloads. Keep paid services off unless expressly authorized. Reuse verified inputs and completed shards. A failed benchmark ends the experiment unless the user has already authorized a specific follow-up.

Run the smallest representative end-to-end case first. Run the relevant synthetic tests, including the one-step update tests in tests/test_teacher33.py and tests/test_teacher34.py. Compare parameter snapshots before and after a single optimizer step. Confirm the intended layers changed, frozen layers did not, gradients are finite and labels, masks, grouping and row identities survive a round trip. Keep benchmark data out of fitting. Validate thresholds on separate groups. Record held-out regressions alongside gains.

For browser comparisons, assert the exact editor contents before scoring each case, accept only expected test dialogs, check model identity and verify a completed fresh result. Test offline reload and small screens. Preserve prior results and private fixtures. Verify the repository, account, branch and license inventory before publishing. Inspect the public artifact for sensitive content. Verify the deployed URL against the tested build.

If a check fails, isolate the cause, add a regression check and resume from the last verified stage. Avoid repeating a full job for a local defect. Never publish private text, checkpoints without distribution clearance or credentials.
