"""VibeKey: hold F13 to dictate. Release reviews the phrase. F14 deletes one word."""
import sys

if sys.platform == "win32":
    from vibekey.windows.app import main
elif sys.platform == "darwin":
    from vibekey.macos.app import main
else:
    from vibekey.linux.app import main

if __name__ == "__main__":
    main()
