-- install.applescript <name>: install macOS from the latest restore image this Mac supports (UTM downloads it from Apple).
-- Returns when the installation has finished. Bounded to 3 hours.
on run argv
  tell application "UTM"
    set vm to virtual machine named (item 1 of argv)
    with timeout of 7200 seconds
      install vm
    end timeout
    repeat 720 times
      set p to query install vm
      if not (installing of p) then return "installed"
      delay 15
    end repeat
    error "installation did not finish in 3 hours"
  end tell
end run
