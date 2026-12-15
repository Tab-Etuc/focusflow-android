"""Run interactive classroom acceptance with the shared isolated course fixture."""
import sys

from scripts.run_web_smoke import main


if __name__ == "__main__":
    sys.argv[1:] = ["classroom.spec.ts", "reverse.spec.ts"]
    main()
