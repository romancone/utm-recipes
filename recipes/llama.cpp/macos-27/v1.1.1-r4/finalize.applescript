-- finalize.applescript <name> <package.utm>: export the stopped VM as a package.
on run argv
  tell application "UTM"
    set vm to virtual machine named (item 1 of argv)
    if status of vm is not stopped then error "the VM is not stopped"
    set c to configuration of vm
    set notes of c to "llama.cpp v1.1.1 with Metal on macOS 27 (arm64). Press Play; the desktop logs in by itself as llama. First steps: the Terminal window that opens, or llama-welcome."
    update configuration of vm with c
    with timeout of 7200 seconds
      export vm to POSIX file (item 2 of argv)
    end timeout
  end tell
end run
