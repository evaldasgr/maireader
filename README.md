# maireader
maireader is a simple manga reader with support for two-page spread reading and JXL and WebP image formats.

# Functionality
- Two-page spread and single page view modes
- Fit to window or 100% zoom mode with panning (toggleable by button or mouse right click)
- Cover page toggle for offsetting the two-page spread view if necessary
- Supports JXL, WebP and other common image formats
- Numerical sorting of filenames (filenames such as 9.jxl, 10.jxl, 11.jxl are loaded in correct order)
- Right-to-left reading

# Requirements
- Python 3
- PyQt6
- PIL
- pillow_jxl (optional, for JXL support)

# Usage
Launch maireader with the path to a directory containing numbered page files (0.jxl, 1.jxl, and so on):
```console
maireader [path]
```
If the path is not specified, the current directory is assumed.
