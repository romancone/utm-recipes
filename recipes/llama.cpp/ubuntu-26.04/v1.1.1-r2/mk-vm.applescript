-- mk-vm.applescript <name> <system.qcow2> <seed.iso> <ssh-port>
-- QEMU backend with the virtio-gpu-gl display: this is what gives the guest Vulkan (Venus).
-- One emulated network interface. During the build, guest SSH is forwarded to 127.0.0.1:<ssh-port> on the Mac only.
on run argv
  set sysPath to POSIX file (item 2 of argv)
  set seedPath to POSIX file (item 3 of argv)
  tell application "UTM"
    with timeout of 600 seconds
      set vm to make new virtual machine with properties {backend:qemu, configuration:{name:(item 1 of argv), architecture:"aarch64", memory:8192, cpu cores:4, hypervisor:true, uefi:true, drives:{{interface:VirtIO, source:sysPath}, {interface:VirtIO, source:seedPath}}, network interfaces:{{mode:emulated, port forwards:{{protocol:TCP, host address:"127.0.0.1", host port:((item 4 of argv) as integer), guest port:22}}}}, displays:{{hardware:"virtio-gpu-gl-pci"}}}}
      return id of vm
    end timeout
  end tell
end run
