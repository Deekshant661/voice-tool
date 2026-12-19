"""Entry point for `python -m voicetool`: starts the Mac app on macOS, the Windows app elsewhere."""
import sys

if sys.platform == "darwin":
    from voicetool.mac.app import main
else:
    from voicetool.app import main

main()
