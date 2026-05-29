"""py2app entry script — keeps the .app launch path tiny."""

import sys

from cardhand.app import main

if __name__ == "__main__":
    sys.exit(main())
