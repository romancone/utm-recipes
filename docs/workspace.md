# The workspace: JupyterLab in every VM

Every base holds JupyterLab on a Python of its own. It is installed and off. You switch it on per VM, and off again. It needs [utm-cli](https://github.com/romancone/utm-cli#install) 0.5.0 or later and a VM made from a base that was built with it.

Application recipes do not install or declare the workspace. It is the same on Ubuntu, Debian and macOS.

## Two modes

| Mode | Command | What runs |
| --- | --- | --- |
| CLI | `utm-cli workspace <name> cli` | JupyterLab is stopped and disabled. SSH and the application stay as they are. A new VM starts in this mode. |
| Web | `utm-cli workspace <name> web` | JupyterLab runs in the VM, on its loopback address only. An SSH forward brings it to the loopback address of your Mac and the command prints the address. |

```bash
utm-cli workspace my-vm web
utm-cli workspace my-vm status
utm-cli workspace my-vm cli
```

The mode survives a restart of the VM. Port 8888 on the Mac is used when it is free; `--port <n>` names another. You can go from CLI to Web and back as often as you like, on the same VM, without touching SSH or the application.

## The token

JupyterLab asks for a token. Each VM makes its own in the guest; no two VMs share one and no base contains one.

```bash
utm-cli workspace my-vm token
```

This is the only command that shows it. Paste it into the page that JupyterLab opens. Do not put it into a command, an address you share, a notebook or a file of the recipe. Whoever owns the Mac can read everything in the VM.

## Files

`~/workspace` in the VM is the folder JupyterLab opens. The same files are there over SSH, in JupyterLab and in an application kernel:

```bash
utm-cli put my-vm notes.ipynb /home/vmuser/workspace/notes.ipynb
utm-cli ssh my-vm 'ls ~/workspace'
```

In a macOS VM the folder is `/Users/vmuser/workspace`.

The folder is on the VM's disk. Removing or replacing the VM deletes it.

## Kernels

JupyterLab's own Python is for JupyterLab. It holds none of an application's packages, and an application's environment holds nothing of JupyterLab. A notebook that should run inside an application's environment needs a kernel of that application. Only applications whose guide says they support notebooks have one.

| The application is | Command | The kernel runs |
| --- | --- | --- |
| a native application with a Python interpreter, such as MLX LM on macOS | `utm-cli workspace <name> kernel <kernel> --python <interpreter>` | in that interpreter in the guest. Give the application's interpreter, as its guide names it. |
| a Linux Compose application whose image has Python | `utm-cli workspace <name> kernel <kernel> --service <Compose service>` | in a one-off container of that service, with its image, settings, volumes and devices. |

`<kernel>` is the name the kernel gets in JupyterLab. The application keeps running while a kernel is in use.

An application that is itself a Python environment registers its own kernel when it is installed, and needs neither command: [PyTorch on macOS](../apps/macos/pytorch/README.md) is one, with the kernel `pytorch`.

An image without Python has no application kernel. The llama.cpp container image is one: its guide says what the workspace offers there instead. A request to an application's HTTP API from a notebook is a use of the API; it does not run the notebook in the application's environment.

## Check that it works

- `utm-cli workspace <name> status` shows the mode, the service and the address.
- In Web mode the address asks for the token and then opens JupyterLab; a notebook cell runs Python and a terminal opens in `~/workspace`.
- Without the forward nothing answers on the Mac, and nothing listens outside the VM's loopback address.
- After `utm-cli workspace <name> cli` the address no longer answers, and `utm-cli ssh <name>` and the application still work.
