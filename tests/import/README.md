# Import check

How a finished package is checked. The check runs on a **copy** of the package that a person opens in UTM and starts with Play; the scripts here only observe and drive the running copy. Nothing is written to the original package.

1. `sh tools/manifest.sh write <output folder>` and copy one package to an empty folder with `cp -R`.
2. `sh tools/manifest.sh verify <output folder>/SHA256SUMS <copy folder>` before the first start.
3. Remove the build instance from UTM and make the output folder unreadable for the time of the check.
4. In UTM: **File → Open**, choose the copy, press **Play**.
5. `sh tests/import/ubuntu.sh <copy.utm> <log folder> 1` or `sh tests/import/macos.sh <copy.utm> <log folder> 1`. Start 1 checks the guest without a model, then adds the test model and checks the workload, then shuts the guest down.
6. Press **Play** again and run the same command with `2`. Start 2 repeats the workload check without changing anything.

For the macOS copy, Remote Login is off. The script needs it for the check only: in the guest open System Settings → General → Sharing and switch Remote Login on (password `llama`) before step 5. This changes the copy, not the original.

## r2: check with an access seed

The procedure above is the one used for `-r1` (guest agent for Ubuntu, Remote Login with the shared password for macOS) and is kept as its record. It does not apply to `-r2`, which has no password to log in with.

For `-r2`, check a copy with a key of your own:

1. `sh tools/manifest.sh digest <package.utm>` must equal `package_digest` in `<package name>.recipe.json`.
2. `cp -cR <package.utm> <copy.utm>`; `chmod -R u+w <copy.utm>`.
3. `sh tools/access-seed.sh <your key>.pub seed.iso`; attach `seed.iso` to the copy in UTM (Drives → New → Import). For Ubuntu also add a port forward to guest port 22 on `127.0.0.1`.
4. Press **Play**, connect with your key, run `llama-verify` (exit 3: guest ready, no model), copy a model in, run `llama-verify` again (exit 0), shut down, start again, run it once more.
5. Compute the digest of the package again: it must not have changed.

On macOS `llama-report` gives the same result in the Terminal window that opens at login and saves it to `~/Library/Logs/llama-verify-report.txt`, without any login from outside.
