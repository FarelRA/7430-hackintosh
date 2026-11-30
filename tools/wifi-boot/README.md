# Wi-Fi boot watchdog

One-shot LaunchDaemon for the ForbiddenItlwm boot stall (upstream issue #20).
Install it with `sudo sh tools/wifi-boot/install.sh`; remove it with
`sudo sh tools/wifi-boot/uninstall.sh`.

These scripts stay POSIX `sh`: they run on the target Mac at boot, where
`python3` may not exist without the Xcode Command Line Tools. The rest of the
repo's tooling is Python 3.
