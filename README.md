# check-folder-size
A little project in python for checking folders and subfolders size. Useful when you are running low on disk space and want to identify heavy folders/files.

![Light theme](docs/screenshot-light.png)

## Features
 - Clean, modern interface with **light and dark themes** (follows your OS setting on Windows, macOS and GNOME; toggle any time).
 - Summary of the scanned folder: location, total size and number of folders/files.
 - Tree view with icons, sizes and a **share-of-parent bar** so heavy items stand out at a glance.
 - Sort by name or size by clicking the column headers.
 - Right-click any item to open it, show it in your file manager or copy its path.
 - Keyboard shortcuts: `Ctrl+O` (`⌘O` on macOS) to choose a folder, `F5` to rescan, `Enter` to open the selected item.
 - Large folders stay responsive: the scan runs in a separate process and sub-folders are loaded when you expand them.
 - No dependencies besides Python 3 and Tkinter.

![Dark theme](docs/screenshot-dark.png)

## Usage
First, ensure you have python 3 and tkinter installed.
For Linux users:
```
python3 ./checksizes.py
```
For Windows users:
```
python ./checksizes.py
```
If you want to check admin/superuser/root/protected folders, ensure you have enough permissions for such folders and files.

### Important: Tkinter must be installed in order to work

Made in Python 3.8.5.
Tested on Windows 10.
Tested on Ubuntu 20.04, however, it will only work in GUI environments.
Tested on WSL 2 using xrdp and remote desktop tool to have GUI desktop.

TO-DO tasks:
 - [ ] Support for symlinks, as it only works with directories.
 - [ ] Realtime showing directories in the GUI. At the present time, although the GUI won't freeze while loading directories, it won't show any folder until it's finished.
 - [ ] Command-line based alternative.

Don't be afraid to post any issue you see while using this tool.