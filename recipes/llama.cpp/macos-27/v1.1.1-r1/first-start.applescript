-- first-start.applescript <name> <user> <password-file>: first start after installation.
-- UTM creates the account, turns on automatic login and Remote Login, and skips Setup Assistant.
-- Remote Login is needed by the build only; seal.sh turns it off again.
on run argv
  set pw to do shell script "cat " & quoted form of (item 3 of argv)
  tell application "UTM"
    set vm to virtual machine named (item 1 of argv)
    with timeout of 600 seconds
      start vm provisioning {username:(item 2 of argv), full name:"llama.cpp guest user", password:pw, automatic login:true, remote login:true}
    end timeout
  end tell
end run
