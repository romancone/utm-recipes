-- mk-vm.applescript <name>
-- Apple Virtualization backend, macOS guest, 4 cores, 8 GB, 64 GB system disk, one shared (NAT) network interface.
-- No shared folder and no bridged interface: the package must not depend on anything on the build Mac.
on run argv
  tell application "UTM"
    with timeout of 600 seconds
      set vm to make new virtual machine with properties {backend:apple, configuration:{name:(item 1 of argv), os:macOS, memory:6144, cpu cores:4, drives:{{guest size:65536}}, network interfaces:{{mode:shared}}, displays:{{dynamic resolution:false}}}}
      return id of vm
    end timeout
  end tell
end run
