-- finalize.applescript <name> <package.utm>
-- Removes what only the build needed (the seed drive and the SSH port forward), then exports the package.
on run argv
  tell application "UTM"
    set vm to virtual machine named (item 1 of argv)
    if status of vm is not stopped then error "the VM is not stopped"
    set c to configuration of vm
    set drives of c to {item 1 of drives of c}
    set network interfaces of c to {{mode:emulated}}
    set notes of c to "llama.cpp v1.1.1 with Vulkan on Ubuntu 26.04 (arm64). Press Play; the console logs in by itself. First steps: /etc/motd in the guest."
    update configuration of vm with c
    with timeout of 3600 seconds
      export vm to POSIX file (item 2 of argv)
    end timeout
  end tell
end run
